"""配色(ライト・ダーク)の切り替えと、やわらかい色のパレット。

Qt の `QStyleHints.setColorScheme` でアプリ全体のライト・ダークを決める。`Unknown` を渡すと
Windows の設定に従う状態に戻る。そのうえで、ライトとダークのそれぞれに、灰色を少しやわらげた
背景と、選んだ強調の色(既定は明るい山吹色)のパレットをあてる。画面の色はすべてパレットから作っているので、
パレットを替えれば描き直しで追従する。
"""

from dataclasses import dataclass, replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from neko_gantcha.domain.models import Accent, Theme

THEME_LABELS = {
    Theme.SYSTEM: "Windows に合わせる",
    Theme.LIGHT: "ライト",
    Theme.DARK: "ダーク",
}

_SCHEMES = {
    Theme.SYSTEM: Qt.ColorScheme.Unknown,
    Theme.LIGHT: Qt.ColorScheme.Light,
    Theme.DARK: Qt.ColorScheme.Dark,
}

ACCENT_LABELS = {
    Accent.AMBER: "山吹色",
    Accent.BLUE: "青",
    Accent.GREEN: "緑",
    Accent.PINK: "桃色",
    Accent.PURPLE: "紫",
}

_Role = QPalette.ColorRole
_Group = QPalette.ColorGroup


@dataclass(frozen=True, slots=True)
class Tones:
    """パレットのもとになる色の組。

    Attributes:
        window: ウィンドウとパネルの背景。
        base: 一覧や入力欄の背景。
        alternate: 一覧の見出し行や、マウスを重ねた行の背景。
        button: ボタンの背景。
        text: 文字。
        muted: 薄い文字(入力欄の案内、使えない項目)。
        line: 枠と罫線。
        accent: 選択などに使う強調の色。
        on_accent: 強調の色の上の文字。
        link: リンクの文字。
    """

    window: str
    base: str
    alternate: str
    button: str
    text: str
    muted: str
    line: str
    accent: str
    on_accent: str
    link: str


LIGHT_TONES = Tones(
    window="#F4F4F2",
    base="#FDFDFC",
    alternate="#F0F0ED",
    button="#FFFFFF",
    text="#2A2B30",
    muted="#6B6C73",
    line="#DCDCD7",
    accent="#F0A43A",
    on_accent="#2A2B30",
    link="#9A5800",
)

DARK_TONES = Tones(
    window="#1C1D21",
    base="#25262B",
    alternate="#2D2E34",
    button="#2F3036",
    text="#ECECEF",
    muted="#A2A3AB",
    line="#3B3C43",
    accent="#F0A43A",
    on_accent="#1C1D21",
    link="#F5B65C",
)


@dataclass(frozen=True, slots=True)
class AccentTones:
    """強調の色と、それに合わせたリンクの色。

    強調の色の上には濃い文字(Tones.on_accent)を置くので、どれも明るめの色にしている。

    Attributes:
        accent: 強調の色。
        link_light: ライトのときのリンクの色。
        link_dark: ダークのときのリンクの色。
    """

    accent: str
    link_light: str
    link_dark: str


ACCENTS = {
    Accent.AMBER: AccentTones("#F0A43A", "#9A5800", "#F5B65C"),
    Accent.BLUE: AccentTones("#6AA8F7", "#1F5FBF", "#8DBEFA"),
    Accent.GREEN: AccentTones("#4CC38A", "#17784A", "#6FD3A2"),
    Accent.PINK: AccentTones("#F28AB6", "#B02F6A", "#F5A3C6"),
    Accent.PURPLE: AccentTones("#AE92F5", "#6A44C6", "#C2ADF8"),
}


def soft_palette(tones: Tones) -> QPalette:
    """色の組からパレットを作る。

    Args:
        tones: 色の組。

    Returns:
        アプリに設定するパレット。
    """
    roles = {
        _Role.Window: tones.window,
        _Role.WindowText: tones.text,
        _Role.Base: tones.base,
        _Role.AlternateBase: tones.alternate,
        _Role.ToolTipBase: tones.button,
        _Role.ToolTipText: tones.text,
        _Role.PlaceholderText: tones.muted,
        _Role.Text: tones.text,
        _Role.Button: tones.button,
        _Role.ButtonText: tones.text,
        _Role.BrightText: tones.on_accent,
        _Role.Light: tones.button,
        _Role.Midlight: tones.alternate,
        _Role.Mid: tones.line,
        _Role.Dark: tones.line,
        _Role.Shadow: tones.line,
        _Role.Highlight: tones.accent,
        _Role.HighlightedText: tones.on_accent,
        _Role.Link: tones.link,
        _Role.LinkVisited: tones.link,
        _Role.Accent: tones.accent,
    }
    palette = QPalette()
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    for role in (_Role.WindowText, _Role.Text, _Role.ButtonText):
        palette.setColor(_Group.Disabled, role, QColor(tones.muted))
    return palette


def tones_for(scheme: Qt.ColorScheme, accent: Accent = Accent.AMBER) -> Tones:
    """ライト・ダークと強調の色に合う色の組を返す。

    Args:
        scheme: 今の配色。
        accent: 強調の色。

    Returns:
        ダークならダーク用、それ以外はライト用の色の組に、強調の色をあてたもの。
    """
    dark = scheme == Qt.ColorScheme.Dark
    tones = DARK_TONES if dark else LIGHT_TONES
    colors = ACCENTS[accent]
    link = colors.link_dark if dark else colors.link_light
    if colors.accent == tones.accent and link == tones.link:
        return tones
    return replace(tones, accent=colors.accent, link=link)


def apply_theme(theme: Theme | str, accent: Accent = Accent.AMBER) -> None:
    """アプリ全体の配色を切り替える。

    Args:
        theme: ライト・ダーク・Windows に合わせる、のどれか。
        accent: 強調の色。
    """
    QApplication.styleHints().setColorScheme(_SCHEMES[Theme(theme)])
    apply_palette(accent)


def apply_palette(accent: Accent = Accent.AMBER) -> None:
    """今のライト・ダークと強調の色に合わせて、やわらかい色のパレットをアプリにあてる。

    Args:
        accent: 強調の色。
    """
    scheme = QApplication.styleHints().colorScheme()
    QApplication.setPalette(soft_palette(tones_for(scheme, accent)))


def reload_stylesheet(app: QApplication) -> None:
    """スタイルシートの palette(...) を新しいパレットで解決し直す。"""
    sheet = app.styleSheet()
    app.setStyleSheet("")
    app.setStyleSheet(sheet)
