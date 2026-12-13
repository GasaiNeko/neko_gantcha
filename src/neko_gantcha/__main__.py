"""起動点。`python -m neko_gantcha` と NekoGantcha.exe の両方から呼ばれる。"""

import contextlib
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import PySide6
from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from neko_gantcha import paths
from neko_gantcha.data import db
from neko_gantcha.data.lock import DataLock, current_owner
from neko_gantcha.services.sharing import LockKeeper
from neko_gantcha.services.store import AppStore, ReadOnlyError
from neko_gantcha.ui.dialogs.lock_dialog import OpenMode, ask_open_mode
from neko_gantcha.ui.main_window import MainWindow
from neko_gantcha.ui.theme import apply_theme

if TYPE_CHECKING:
    from types import TracebackType

_TITLE = "ねこがんちゃ"


def _load_stylesheet() -> str:
    qss = paths.resource_path("ui", "resources", "style.qss")
    try:
        return qss.read_text(encoding="utf-8")
    except OSError:
        return ""


def _install_translations(app: QApplication) -> None:
    """標準ダイアログ(色の選択、ファイルの選択など)のボタンや文言を日本語にする。"""
    folders = [
        Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)),
        Path(PySide6.__file__).resolve().parent / "translations",
    ]
    for name in ("qtbase_ja", "qt_ja"):
        for folder in folders:
            translator = QTranslator(app)
            if translator.load(QLocale(QLocale.Language.Japanese), name, "", str(folder)) or (
                translator.load(name, str(folder))
            ):
                app.installTranslator(translator)
                break


def _install_read_only_hook() -> None:
    """読み取り専用のときに変更しようとしても、落ちずに知らせるようにする。

    画面の側で変更の操作は止めているが、止めそこねた操作があったときの受け皿にする。
    """
    previous = sys.excepthook

    def hook(
        kind: type[BaseException], value: BaseException, traceback: TracebackType | None
    ) -> None:
        if isinstance(value, ReadOnlyError):
            QMessageBox.information(None, _TITLE, str(value))
            return
        previous(kind, value, traceback)

    sys.excepthook = hook


def _show_error(text: str) -> None:
    QMessageBox.critical(None, _TITLE, text)


def _acquire(lock: DataLock) -> str | OpenMode | None:
    """データフォルダのロックを取る。ほかの人が編集中なら開き方を選ばせる。

    Returns:
        編集用に開けるなら None。読み取り専用で開くなら編集している人の名前。
        終了するなら OpenMode.QUIT。ロックファイルを作れなければ OSError が伝わる。
    """
    now = datetime.now()
    holder = lock.try_acquire(now)
    if holder is None:
        return None
    mode = ask_open_mode(holder, unknown=holder.is_unknown)
    if mode is OpenMode.FORCE:
        lock.force_acquire(now)
        return None
    if mode is OpenMode.READ_ONLY:
        return "ほかの人" if holder.is_unknown else holder.label
    return OpenMode.QUIT


def _open(editor: str | None) -> sqlite3.Connection | None:
    """DB を開く。開けなければ知らせて None を返す。

    Returns:
        DB の接続。開けなければ None。
    """
    try:
        if editor is None:
            return db.open_database(paths.db_path())
        return db.open_read_only(paths.db_path())
    except (db.MigrationError, sqlite3.Error, OSError) as exc:
        _show_error(
            f"データベースを開けないため起動できません。\n\n場所: {paths.db_path()}\n原因: {exc}"
        )
        return None


def main() -> int:
    """アプリを起動し、ウィンドウを閉じるまで動かす。

    Returns:
        終了コード。データフォルダや DB を開けなければ 1。
    """
    app = QApplication(sys.argv)
    app.setApplicationName("NekoGantcha")
    _install_translations(app)
    app.setWindowIcon(QIcon(str(paths.resource_path("ui", "resources", "neko_gantcha.ico"))))

    try:
        data_dir = paths.ensure_data_dir()
        lock = DataLock(data_dir, current_owner(datetime.now()))
        editor = _acquire(lock)
    except OSError as exc:
        _show_error(
            "データフォルダに書き込めないため起動できません。\n"
            "Program Files 以外の書き込み可能な場所に置いてください。\n\n"
            f"場所: {paths.data_dir()}\n原因: {exc}"
        )
        return 1
    if editor is OpenMode.QUIT:
        return 0
    editor_name = editor if isinstance(editor, str) else None
    conn = _open(editor_name)
    if conn is None:
        if editor_name is None:
            lock.release()
        return 1

    app.setStyleSheet(_load_stylesheet())
    store = AppStore(conn)
    if editor_name is not None:
        store.enter_read_only(editor_name)
    _install_read_only_hook()
    apply_theme(store.theme(), store.accent())
    # バックアップに失敗しても起動は続ける。次回の起動でまた試す
    with contextlib.suppress(OSError, sqlite3.Error):
        store.auto_backup(paths.backup_dir())
    store.start_clock()
    keeper = LockKeeper(store, lock)
    keeper.start()
    window = MainWindow(store, data_dir)
    window.show()
    try:
        return app.exec()
    finally:
        keeper.stop()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
