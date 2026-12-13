"""データフォルダの使用中の印(ロック)の判定。Qt にもファイルにも依存しない。

データフォルダを共有フォルダに置いて複数の PC から開くと、SQLite のロックが確実には効かず、
DB が壊れるおそれがある。そこで、編集できるのは最初に開いた1人だけにし、その人の情報を
ロックファイルに書いておく。開いている間は一定の間隔で時刻(ハートビート)を更新し、
更新が長く途絶えたロックは、異常終了で残ったものとみなして引き継げるようにする。
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

HEARTBEAT_INTERVAL = timedelta(minutes=1)
# PC どうしの時計のずれや、ネットワークの一時的な切断で取り上げないよう、長めにとる
STALE_AFTER = timedelta(minutes=5)


@dataclass(frozen=True, slots=True)
class LockOwner:
    """データフォルダを編集用に開いている人。

    Attributes:
        host: PC の名前。
        user: Windows のユーザー名。
        pid: アプリのプロセス ID。
        token: 開くたびに作る乱数。自分のロックかどうかの判定に使う。
        started_at: 開いた日時。
        heartbeat_at: 最後に使用中であることを書いた日時。
    """

    host: str
    user: str
    pid: int
    token: str
    started_at: datetime
    heartbeat_at: datetime

    @property
    def label(self) -> str:
        """画面に出す名前。

        Returns:
            `ユーザー名(PC の名前)` の形の文字列。
        """
        return f"{self.user}({self.host})"

    @property
    def is_unknown(self) -> bool:
        """ロックファイルが読めず、だれのロックかわからないか。"""
        return not self.token

    def is_stale(self, now: datetime) -> bool:
        """ハートビートが長く途絶えていて、もう使われていないとみなせるか。

        Args:
            now: 現在の日時。

        Returns:
            最後のハートビートから STALE_AFTER より長くたっていれば True。
        """
        return now - self.heartbeat_at > STALE_AFTER

    def beat(self, now: datetime) -> LockOwner:
        """ハートビートの日時を進めたものを返す。

        Args:
            now: 現在の日時。

        Returns:
            heartbeat_at を now にしたロックの持ち主。
        """
        return replace(self, heartbeat_at=now)

    def to_dict(self) -> dict[str, str | int]:
        """ロックファイルに書く形にする。

        Returns:
            JSON にできる辞書。日時は ISO 8601 の文字列。
        """
        return {
            "host": self.host,
            "user": self.user,
            "pid": self.pid,
            "token": self.token,
            "started_at": self.started_at.isoformat(),
            "heartbeat_at": self.heartbeat_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> LockOwner:
        """ロックファイルから読んだ辞書を戻す。

        Args:
            data: to_dict() で作った形の辞書。

        Returns:
            ロックの持ち主。

        Raises:
            TypeError: 項目が足りない、または型が違う場合。日時の形が違えば ValueError が伝わる。
        """
        host, user, token = data.get("host"), data.get("user"), data.get("token")
        pid = data.get("pid")
        started, beat = data.get("started_at"), data.get("heartbeat_at")
        if not (isinstance(host, str) and isinstance(user, str) and isinstance(token, str)):
            msg = f"ロックファイルの形が違います：{data!r}"
            raise TypeError(msg)
        if not (isinstance(pid, int) and isinstance(started, str) and isinstance(beat, str)):
            msg = f"ロックファイルの形が違います：{data!r}"
            raise TypeError(msg)
        return cls(
            host=host,
            user=user,
            pid=pid,
            token=token,
            started_at=datetime.fromisoformat(started),
            heartbeat_at=datetime.fromisoformat(beat),
        )
