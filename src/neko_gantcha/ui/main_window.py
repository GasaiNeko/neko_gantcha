"""メインウィンドウ。左: 絞り込み / 中央: ToDo・カレンダー・ガント / 右: 詳細。"""

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QProcess, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from neko_gantcha import paths
from neko_gantcha.data.transfer import TransferError
from neko_gantcha.relaunch import relaunch_command
from neko_gantcha.services.store import VIEW_CALENDAR, VIEW_GANTT, VIEW_TODO
from neko_gantcha.ui.calendar_view import CalendarView
from neko_gantcha.ui.detail_panel import DetailPanel
from neko_gantcha.ui.dialogs.lock_dialog import show_lock_lost
from neko_gantcha.ui.dialogs.settings_dialog import SettingsDialog
from neko_gantcha.ui.filter_panel import FilterPanel
from neko_gantcha.ui.gantt_view import GanttView
from neko_gantcha.ui.theme import apply_palette, apply_theme, reload_stylesheet
from neko_gantcha.ui.todo_view import TodoView

if TYPE_CHECKING:
    from neko_gantcha.services.store import AppStore


class MainWindow(QMainWindow):
    """メインウィンドウ。左に絞り込み、中央に3つのビュー、右に詳細を並べる。

    Args:
        store: データ操作の窓口。
        data_dir: データフォルダ。
    """

    def __init__(self, store: AppStore, data_dir: Path) -> None:
        super().__init__()
        self._store = store
        self._data_dir = data_dir
        self._backup_dir = data_dir / paths.BACKUP_DIR_NAME
        self._was_read_only = store.read_only
        self.resize(1280, 800)
        self.setMinimumSize(960, 600)

        self.filter_panel = FilterPanel(store)
        self.todo_view = TodoView(store)
        self.calendar_view = CalendarView(store)
        self.gantt_view = GanttView(store)
        self.detail_panel = DetailPanel(store)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self.todo_view, "ToDo")
        self.tabs.addTab(self.calendar_view, "カレンダー")
        self.tabs.addTab(self.gantt_view, "ガント")

        self.setCentralWidget(self._build_central())

        self._views = {
            VIEW_TODO: self.todo_view,
            VIEW_CALENDAR: self.calendar_view,
            VIEW_GANTT: self.gantt_view,
        }
        store.reveal_requested.connect(self._show_view)
        store.theme_changed.connect(self._apply_theme)
        # 強調の色はライト・ダークを変えないので、ここで描き直しを予約する
        store.accent_changed.connect(self._on_color_scheme_changed)
        # 設定画面での切り替えも、Windows 側の切り替えも、ここで受けて描き直す
        QApplication.styleHints().colorSchemeChanged.connect(self._on_color_scheme_changed)
        self._restyle_pending = False
        self._build_menu()
        store.read_only_changed.connect(self._on_read_only_changed)
        self._show_read_only()

        self.statusBar().showMessage(f"データフォルダ: {data_dir}")
        self.todo_view.focus_input()

    def _build_central(self) -> QWidget:
        """読み取り専用の帯と、左・中央・右の3つのペインを並べる。

        Returns:
            ウィンドウの中身。
        """
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.filter_panel)
        splitter.addWidget(self.tabs)
        splitter.addWidget(self.detail_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([210, 710, 360])
        splitter.setChildrenCollapsible(False)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(8, 6, 8, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_banner())
        layout.addWidget(splitter, 1)
        return central

    def _build_banner(self) -> QFrame:
        """読み取り専用のときに上に出す帯を作る。

        Returns:
            文言と「編集用に開き直す」ボタンを並べた帯。
        """
        self._banner = QFrame()
        self._banner.setObjectName("readOnlyBanner")
        self._banner_text = QLabel()
        self._banner_text.setWordWrap(True)
        self._reopen_button = QPushButton("編集用に開き直す")
        self._reopen_button.setToolTip("このウィンドウを閉じて、編集できる状態で開き直す")
        self._reopen_button.clicked.connect(self._reopen_for_editing)
        layout = QHBoxLayout(self._banner)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._banner_text, 1)
        layout.addWidget(self._reopen_button)
        return self._banner

    # --- メニュー ---

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("ファイル(&F)")
        file_menu.addAction("JSON にエクスポート…", self.export_json)
        self._import_action = file_menu.addAction("JSON からインポート…", self.import_json)
        file_menu.addSeparator()
        self._backup_action = file_menu.addAction("今すぐバックアップ", self.backup_now)
        file_menu.addAction("バックアップのフォルダを開く", self.open_backup_dir)
        file_menu.addSeparator()
        file_menu.addAction("終了", QKeySequence("Ctrl+Q"), self.close)
        settings = self.menuBar().addAction("設定(&S)…")
        settings.setShortcut(QKeySequence("Ctrl+,"))
        settings.triggered.connect(self.open_settings)

    def open_settings(self) -> None:
        """設定画面を開く。"""
        SettingsDialog(self._store, self).exec()

    def export_json(self) -> None:
        """保存先を選ばせて、全データを JSON に書き出す。"""
        default = self._data_dir / f"neko_gantcha-{self._store.now():%Y%m%d}.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "JSON にエクスポート", str(default), "JSON (*.json)"
        )
        if not path:
            return
        try:
            self._store.export_json(Path(path))
        except OSError as exc:
            QMessageBox.warning(self, "エクスポート", f"書き出せませんでした。\n{exc}")
            return
        self.statusBar().showMessage(f"エクスポートしました: {path}", 10_000)

    def import_json(self) -> None:
        """ファイルを選ばせ、確認のうえで今のデータを JSON の内容に置き換える。"""
        path, _ = QFileDialog.getOpenFileName(
            self, "JSON からインポート", str(self._data_dir), "JSON (*.json)"
        )
        if not path:
            return
        answer = QMessageBox.warning(
            self,
            "インポート",
            "今のデータをすべて、選んだファイルの内容に置き換えます。\n"
            "置き換える前の状態はバックアップのフォルダに保存します。\n\n続けますか?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            counts = self._store.import_json(Path(path), self._backup_dir)
        except (TransferError, OSError) as exc:
            QMessageBox.warning(self, "インポート", f"読み込めませんでした。\n{exc}")
            return
        QMessageBox.information(
            self,
            "インポート",
            f"読み込みました。タスク {counts.get('tasks', 0)} 件、"
            f"イベント {counts.get('events', 0)} 件、プロジェクト {counts.get('projects', 0)} 件。",
        )

    def backup_now(self) -> None:
        """今の DB をバックアップのフォルダに写す。"""
        try:
            path = self._store.backup_now(self._backup_dir)
        except OSError as exc:
            QMessageBox.warning(self, "バックアップ", f"バックアップできませんでした。\n{exc}")
            return
        self.statusBar().showMessage(f"バックアップしました: {path.name}", 10_000)

    def open_backup_dir(self) -> None:
        """バックアップのフォルダをエクスプローラーで開く。"""
        self._backup_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._backup_dir)))

    # --- 読み取り専用 ---

    def _on_read_only_changed(self) -> None:
        """編集中にロックを取られたら知らせ、帯とメニューを合わせる。"""
        self._show_read_only()
        if self._store.read_only and not self._was_read_only:
            self._was_read_only = True
            show_lock_lost(self._store.editor)

    def _show_read_only(self) -> None:
        """読み取り専用なら、タイトルと帯でそのことを示し、変更するメニューを止める。"""
        store = self._store
        read_only = store.read_only
        self.setWindowTitle("ねこがんちゃ(読み取り専用)" if read_only else "ねこがんちゃ")
        self._import_action.setEnabled(not read_only)
        # バックアップは編集している人のアプリがとる
        self._backup_action.setEnabled(not read_only)
        self._banner.setVisible(read_only)
        self._reopen_button.setVisible(store.editor_left)
        if store.editor_left:
            self._banner_text.setText(
                f"読み取り専用：{store.editor} がアプリを閉じました。"
                "「編集用に開き直す」を押すと編集できます。"
            )
        elif read_only:
            self._banner_text.setText(
                f"読み取り専用：{store.editor} が編集中です。変更は数秒おきに読み込んで表示します。"
            )

    def _reopen_for_editing(self) -> None:
        """アプリを新しく起動し、このウィンドウを閉じる。

        新しいアプリがロックを取って編集用に開く。その間にほかの人が編集用に開いていたら、
        新しいアプリが起動時の確認を出す。
        """
        program, arguments = relaunch_command()
        started, _pid = QProcess.startDetached(program, arguments, str(Path.cwd()))
        if not started:
            QMessageBox.warning(
                self,
                "ねこがんちゃ",
                "アプリを開き直せませんでした。いったん閉じてから、もう一度起動してください。",
            )
            return
        self.close()

    def _show_view(self, name: str) -> None:
        """「○○で表示」で指定されたビューのタブに切り替える。"""
        view = self._views.get(name)
        if view is not None:
            self.tabs.setCurrentWidget(view)

    # --- 配色 ---

    def _apply_theme(self) -> None:
        """設定画面で変えたライト・ダークを、今の強調の色とあわせてあてる。"""
        apply_theme(self._store.theme(), self._store.accent())

    def _on_color_scheme_changed(self) -> None:
        """配色が変わったら、描き直しを1回にまとめて予約する。"""
        if self._restyle_pending:
            return
        self._restyle_pending = True
        QTimer.singleShot(0, self._restyle)

    def _restyle(self) -> None:
        """配色が変わったあと、スタイルシートとパレットから作った色を作り直す。"""
        self._restyle_pending = False
        apply_palette(self._store.accent())
        app = QApplication.instance()
        if isinstance(app, QApplication):
            reload_stylesheet(app)
        self.todo_view.rebuild()
        self.calendar_view.refresh()
        self.gantt_view.refresh()
