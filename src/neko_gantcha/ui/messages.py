"""確認と知らせのメッセージボックス。

文には名前などのデータが入るので、文字は書かれたとおりに出し、HTML としては扱わない。
QMessageBox の静的関数は、文が HTML に見えると HTML として表示し、中のリンクも押せてしまう。
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget

_Button = QMessageBox.StandardButton


def plain_box(
    parent: QWidget | None, title: str, text: str, *, icon: QMessageBox.Icon
) -> QMessageBox:
    """文を HTML として扱わないメッセージボックスを作る。

    Args:
        parent: 親のウィジェット。
        title: タイトル。
        text: 本文。
        icon: アイコン。

    Returns:
        ボタンをまだ持たないメッセージボックス。
    """
    box = QMessageBox(icon, title, "", _Button.NoButton, parent)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(text)
    return box


def ask_yes_no(
    parent: QWidget | None,
    title: str,
    text: str,
    *,
    icon: QMessageBox.Icon = QMessageBox.Icon.Question,
) -> bool:
    """「はい」「いいえ」で確かめる。既定のボタンは「いいえ」にする。

    Args:
        parent: 親のウィジェット。
        title: タイトル。
        text: 本文。
        icon: アイコン。

    Returns:
        「はい」を押したら True。
    """
    box = plain_box(parent, title, text, icon=icon)
    box.setStandardButtons(_Button.Yes | _Button.No)
    box.setDefaultButton(_Button.No)
    box.exec()
    return box.clickedButton() is box.button(_Button.Yes)


def warn(parent: QWidget | None, title: str, text: str) -> None:
    """警告を出す。

    Args:
        parent: 親のウィジェット。
        title: タイトル。
        text: 本文。
    """
    _show(plain_box(parent, title, text, icon=QMessageBox.Icon.Warning))


def inform(parent: QWidget | None, title: str, text: str) -> None:
    """知らせを出す。

    Args:
        parent: 親のウィジェット。
        title: タイトル。
        text: 本文。
    """
    _show(plain_box(parent, title, text, icon=QMessageBox.Icon.Information))


def _show(box: QMessageBox) -> None:
    """OK だけのボタンを付けて表示する。"""
    box.setStandardButtons(_Button.Ok)
    box.exec()
