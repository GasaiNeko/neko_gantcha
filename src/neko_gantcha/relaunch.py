"""アプリを開き直すときのコマンド。

読み取り専用で開いていて、編集していた人がアプリを閉じたとき、新しくアプリを起動して
編集用に開き直す。exe ならその exe を、開発実行なら `python -m neko_gantcha` を起動する。
"""

import sys
from typing import TYPE_CHECKING

from neko_gantcha import paths

if TYPE_CHECKING:
    from collections.abc import Sequence

PACKAGE = "neko_gantcha"


def relaunch_command(arguments: Sequence[str] | None = None) -> tuple[str, list[str]]:
    """今のアプリをもう一度起動するコマンドを返す。

    Args:
        arguments: アプリに渡す引数。None なら今の起動の引数をそのまま使う。

    Returns:
        (起動するプログラム, 引数の一覧)。
    """
    args = list(sys.argv[1:] if arguments is None else arguments)
    if paths.is_frozen():
        return sys.executable, args
    return sys.executable, ["-m", PACKAGE, *args]
