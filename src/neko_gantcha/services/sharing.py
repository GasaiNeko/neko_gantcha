"""共有フォルダで使うときの、ロックのハートビートと、読み取り専用での読み直し。

編集用に開いたアプリは、ロックのハートビートを一定の間隔で更新する。ほかの人にロックを
取られていたら(ネットワークが長く切れたなど)、それ以上書かないよう読み取り専用に切り替える。
読み取り専用で開いたアプリは、短い間隔で DB の変更を確かめて描き直し、編集していた人が
閉じたかどうかも確かめる。
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer

from neko_gantcha.domain.lock import HEARTBEAT_INTERVAL

if TYPE_CHECKING:
    from neko_gantcha.data.lock import DataLock
    from neko_gantcha.services.store import AppStore

POLL_INTERVAL_MS = 5_000  # 読み取り専用のとき、DB の変更を確かめる間隔
_UNKNOWN_EDITOR = "ほかの人"


class LockKeeper(QObject):
    """ロックを保ち、読み取り専用のときは DB の変更を取り込む。

    Args:
        store: データ操作の窓口。
        lock: データフォルダのロック。
        parent: 親の QObject。
    """

    def __init__(self, store: AppStore, lock: DataLock, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._lock = lock
        self._heartbeat = QTimer(self)
        self._heartbeat.setInterval(int(HEARTBEAT_INTERVAL.total_seconds() * 1000))
        self._heartbeat.timeout.connect(self.beat)
        self._poll = QTimer(self)
        self._poll.setInterval(POLL_INTERVAL_MS)
        self._poll.timeout.connect(self.poll)
        store.read_only_changed.connect(self._switch_timers)

    def start(self) -> None:
        """読み取り専用かどうかに合わせてタイマーを動かす。"""
        self._switch_timers()

    def stop(self) -> None:
        """タイマーを止め、編集用に開いていたならロックを消す。"""
        self._heartbeat.stop()
        self._poll.stop()
        if not self._store.read_only:
            self._lock.release()

    def beat(self) -> None:
        """ロックのハートビートを更新する。ロックを失っていたら読み取り専用にする。"""
        if self._lock.refresh(self._store.now()):
            return
        holder = self._lock.holder()
        self._store.enter_read_only(holder.label if holder is not None else _UNKNOWN_EDITOR)

    def poll(self) -> None:
        """ほかの人の変更を取り込み、編集していた人が閉じたかを確かめる。"""
        self._store.check_external_changes()
        holder = self._lock.holder()
        if holder is None or holder.is_stale(self._store.now()):
            self._store.mark_editor_left()

    def _switch_timers(self) -> None:
        if self._store.read_only:
            self._heartbeat.stop()
            self._poll.start()
        else:
            self._poll.stop()
            self._heartbeat.start()
