"""データフォルダのロックファイルの読み書き。

ロックファイルは、無いときだけ作れる方法(排他的な作成)で作るので、2人が同時に開いても
作れるのは1人だけになる。中身の書き換えは別名で書いてから置き換え、読む側が書きかけの
ファイルを読まないようにする。
"""

import getpass
import json
import os
import platform
import secrets
import time
from typing import TYPE_CHECKING

from neko_gantcha.domain.lock import LockOwner

if TYPE_CHECKING:
    from datetime import datetime
    from pathlib import Path

LOCK_FILE_NAME = "neko_gantcha.lock"
_UNKNOWN = "不明"
_ACQUIRE_ATTEMPTS = 3  # 古いロックを消してから作り直すときの試行回数
# Windows では、ほかのプログラム(ウイルス対策など)が一瞬ファイルを開いていると置き換えに
# 失敗するので、少し待ってやり直す
_REPLACE_ATTEMPTS = 5
_REPLACE_WAIT = 0.05  # 秒


def current_owner(now: datetime) -> LockOwner:
    """このアプリをロックの持ち主として表す。

    Args:
        now: 現在の日時。

    Returns:
        PC の名前、ユーザー名、プロセス ID と、新しい乱数を持つロックの持ち主。
    """
    try:
        user = getpass.getuser()
    except OSError:
        user = _UNKNOWN
    return LockOwner(
        host=platform.node() or _UNKNOWN,
        user=user,
        pid=os.getpid(),
        token=secrets.token_hex(8),
        started_at=now,
        heartbeat_at=now,
    )


def read_lock(path: Path) -> LockOwner | None:
    """ロックファイルを読む。

    Args:
        path: ロックファイルのパス。

    Returns:
        ロックの持ち主。ファイルがなければ None。

    Raises:
        ValueError: ファイルはあるが、読めない形になっている場合。
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        # JSON の形が違えば ValueError、辞書でなければ AttributeError、項目が違えば TypeError、
        # 入れ子が深すぎれば RecursionError
        return LockOwner.from_dict(json.loads(text))
    except (ValueError, TypeError, AttributeError, RecursionError) as exc:
        msg = f"ロックファイルを読めません：{path}"
        raise ValueError(msg) from exc


class DataLock:
    """データフォルダを編集用に開いている印。

    Args:
        folder: データフォルダ。
        owner: このアプリを表すロックの持ち主。
    """

    def __init__(self, folder: Path, owner: LockOwner) -> None:
        self._path = folder / LOCK_FILE_NAME
        self._owner = owner

    @property
    def path(self) -> Path:
        """ロックファイルのパス。"""
        return self._path

    @property
    def owner(self) -> LockOwner:
        """このアプリを表すロックの持ち主。"""
        return self._owner

    def holder(self) -> LockOwner | None:
        """今ロックを持っている人を返す。

        Returns:
            ロックの持ち主。ロックがない、または読めなければ None。
        """
        try:
            return read_lock(self._path)
        except OSError, ValueError:
            return None

    def try_acquire(self, now: datetime) -> LockOwner | None:
        """ロックを取る。古いロックは異常終了の残りとみなして引き継ぐ。

        Args:
            now: 現在の日時。

        Returns:
            取れたら None。ほかの人が使っていれば、その人。ロックファイルが読めないときは、
            使っている人がいるかもしれないので取らず、名前が「不明」の持ち主を返す。
            ロックファイルを作れない場合(書き込みの権限がないなど)は OSError がそのまま伝わる。
        """
        self._owner = self._owner.beat(now)
        holder: LockOwner | None = None
        for _ in range(_ACQUIRE_ATTEMPTS):
            if self._create():
                return None
            try:
                holder = read_lock(self._path)
            except ValueError:
                # 書き換えの途中か、壊れている。使っている人がいるかもしれないので取らない
                return self._unknown_holder(now)
            if holder is not None and not holder.is_stale(now):
                return holder
            # 古いロック(または消えた直後)。消してから作り直す。古いロックが残っているところへ
            # 2人がほぼ同時に起動したときだけは、2人とも取れたと判断することがありうる
            if holder is not None:
                self._path.unlink(missing_ok=True)
        return holder if holder is not None else self._unknown_holder(now)

    def force_acquire(self, now: datetime) -> None:
        """ほかの人のロックを消して、自分のロックにする。

        使っている人がいないとわかっているときだけ使う(異常終了で残ったロックなど)。

        Args:
            now: 現在の日時。
        """
        self._owner = self._owner.beat(now)
        self._write()

    def refresh(self, now: datetime) -> bool:
        """自分のロックのハートビートを更新する。

        Args:
            now: 現在の日時。

        Returns:
            更新できたら True。ロックがほかの人に移っていたら False。
        """
        if not self._is_mine():
            return False
        self._owner = self._owner.beat(now)
        try:
            self._write()
        except OSError:
            # ネットワークが一時的に切れたなど。次の更新でまた試す
            return True
        return True

    def release(self) -> None:
        """自分のロックなら消す。"""
        if self._is_mine():
            self._path.unlink(missing_ok=True)

    def _is_mine(self) -> bool:
        holder = self.holder()
        return holder is not None and holder.token == self._owner.token

    def _create(self) -> bool:
        """ロックファイルが無いときだけ作る。

        Returns:
            作れたら True。すでにあれば False。
        """
        try:
            with self._path.open("x", encoding="utf-8") as file:
                file.write(self._text())
        except FileExistsError:
            return False
        return True

    def _write(self) -> None:
        """ロックファイルを書き換える。別名で書いてから置き換える。"""
        temporary = self._path.with_name(f"{self._path.name}.{self._owner.token}.tmp")
        temporary.write_text(self._text(), encoding="utf-8")
        for _ in range(_REPLACE_ATTEMPTS - 1):
            try:
                temporary.replace(self._path)
            except PermissionError:
                time.sleep(_REPLACE_WAIT)
            else:
                return
        temporary.replace(self._path)

    def _text(self) -> str:
        return json.dumps(self._owner.to_dict(), ensure_ascii=False)

    @staticmethod
    def _unknown_holder(now: datetime) -> LockOwner:
        return LockOwner(_UNKNOWN, _UNKNOWN, 0, "", now, now)
