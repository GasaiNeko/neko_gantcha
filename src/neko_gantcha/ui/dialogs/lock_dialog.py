"""起動時に、ほかの人がデータを編集中だったときの確認。"""

from enum import Enum, auto
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QMessageBox

if TYPE_CHECKING:
    from neko_gantcha.domain.lock import LockOwner

_TITLE = "ねこがんちゃ"


class OpenMode(Enum):
    """ほかの人が編集中のときの開き方。"""

    READ_ONLY = auto()  # 読み取り専用で開く
    FORCE = auto()  # 編集中の印を消して、編集用に開く
    QUIT = auto()  # 開かずに終わる


def ask_open_mode(holder: LockOwner, *, unknown: bool) -> OpenMode:
    """ほかの人が編集中であることを知らせ、開き方を選ばせる。

    Args:
        holder: 編集している人。
        unknown: ロックファイルが読めず、だれが編集中かわからない場合は True。

    Returns:
        選んだ開き方。
    """
    box = QMessageBox(QMessageBox.Icon.Information, _TITLE, "")
    if unknown:
        box.setText("ほかの人がこのデータを編集中の可能性があります。")
    else:
        box.setText(
            f"{holder.label} が {holder.started_at:%m/%d %H:%M} からこのデータを編集中です。"
        )
    box.setInformativeText(
        "同時に編集するとデータが壊れるおそれがあるため、編集できるのは1人だけです。\n"
        "読み取り専用で開くと、編集中の人の変更が少し遅れて表示されます。"
    )
    read_only = box.addButton("読み取り専用で開く", QMessageBox.ButtonRole.AcceptRole)
    force = box.addButton("編集中の印を消して開く…", QMessageBox.ButtonRole.DestructiveRole)
    box.addButton("終了", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(read_only)
    box.exec()
    clicked = box.clickedButton()
    if clicked is read_only:
        return OpenMode.READ_ONLY
    if clicked is force and _confirm_force(holder, unknown=unknown):
        return OpenMode.FORCE
    if clicked is force:
        return ask_open_mode(holder, unknown=unknown)
    return OpenMode.QUIT


def _confirm_force(holder: LockOwner, *, unknown: bool) -> bool:
    """編集中の印を消してよいか確かめる。

    Returns:
        消してよければ True。
    """
    who = "ほかの人" if unknown else holder.label
    answer = QMessageBox.warning(
        None,
        _TITLE,
        f"{who} がアプリを開いたままなら、データが壊れるおそれがあります。\n"
        "相手のアプリが異常終了したなど、だれも使っていないとわかっているときだけ続けてください。\n\n"
        "編集中の印を消して開きますか?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return answer == QMessageBox.StandardButton.Yes


def show_lock_lost(editor: str) -> None:
    """編集中にロックをほかの人に取られ、読み取り専用に切り替えたことを知らせる。

    Args:
        editor: 今編集している人。
    """
    QMessageBox.warning(
        None,
        _TITLE,
        f"{editor} がこのデータを編集用に開いたため、読み取り専用に切り替えました。\n"
        "これより後の変更は保存されません。",
    )
