"""読み取り専用で開いているときに、データを変える操作を使えなくする。

読み取り専用になるのは、起動したときか、編集中にロックをほかの人に取られたときだけで、
途中から編集できるようには戻らない。そのため、使えなくするだけで、戻す処理は持たない。
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject

if TYPE_CHECKING:
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

    from neko_gantcha.services.store import AppStore


class EditGuard(QObject):
    """読み取り専用のとき、データを変える部品を使えなくする。

    Args:
        store: データ操作の窓口。
        parent: 親の QObject。
    """

    def __init__(self, store: AppStore, parent: QObject) -> None:
        super().__init__(parent)
        self._store = store
        self._widgets: list[QWidget] = []
        self._texts: list[QLineEdit | QPlainTextEdit] = []
        store.read_only_changed.connect(self.apply)

    @property
    def editable(self) -> bool:
        """データを変えてよいか(読み取り専用でないか)。"""
        return not self._store.read_only

    def add(self, *widgets: QWidget) -> None:
        """読み取り専用のときに無効にする部品を加える。

        Args:
            *widgets: データを変える部品。
        """
        self._widgets.extend(widgets)
        self.apply()

    def add_text(self, *edits: QLineEdit | QPlainTextEdit) -> None:
        """読み取り専用のときに書き換えだけを止める入力欄を加える。内容は選んでコピーできる。

        Args:
            *edits: 内容を見せたい入力欄。
        """
        self._texts.extend(edits)
        self.apply()

    def apply(self) -> None:
        """読み取り専用なら、加えた部品を使えなくする。"""
        if self.editable:
            return
        for widget in self._widgets:
            widget.setEnabled(False)
        for edit in self._texts:
            edit.setReadOnly(True)

    def lock(self, *actions: QAction) -> None:
        """読み取り専用なら、メニュー項目を使えなくする。

        Args:
            *actions: データを変えるメニュー項目。
        """
        if self.editable:
            return
        for action in actions:
            action.setEnabled(False)
