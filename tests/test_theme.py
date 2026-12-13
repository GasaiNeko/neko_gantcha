"""やわらかい色のパレット(ui/theme.py)のテスト。文字が読める濃さの差があるかを確かめる。"""

import math
from typing import TYPE_CHECKING

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

from neko_gantcha.domain.models import Accent
from neko_gantcha.ui.theme import (
    ACCENT_LABELS,
    ACCENTS,
    DARK_TONES,
    LIGHT_TONES,
    soft_palette,
    tones_for,
)

if TYPE_CHECKING:
    from neko_gantcha.ui.theme import Tones

TONES = [LIGHT_TONES, DARK_TONES]
SCHEMES = [Qt.ColorScheme.Light, Qt.ColorScheme.Dark]


def _luminance(color: str) -> float:
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.04045 else math.pow((value + 0.055) / 1.055, 2.4)

    qcolor = QColor(color)
    red, green, blue = (channel(c) for c in (qcolor.redF(), qcolor.greenF(), qcolor.blueF()))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first: str, second: str) -> float:
    """WCAG のコントラスト比。"""
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("tones", TONES)
def test_text_is_readable(tones: Tones) -> None:
    for ground in (tones.window, tones.base, tones.alternate, tones.button):
        assert contrast(tones.text, ground) >= 7, ground
        assert contrast(tones.muted, ground) >= 4.5, ground
    assert contrast(tones.on_accent, tones.accent) >= 4.5
    assert contrast(tones.link, tones.base) >= 4.5


@pytest.mark.parametrize("tones", TONES)
def test_palette_uses_tones(tones: Tones) -> None:
    palette = soft_palette(tones)
    role = QPalette.ColorRole
    assert palette.color(role.Base) == QColor(tones.base)
    assert palette.color(role.Text) == QColor(tones.text)
    assert palette.color(role.Highlight) == QColor(tones.accent)
    assert palette.color(role.HighlightedText) == QColor(tones.on_accent)
    assert palette.color(QPalette.ColorGroup.Disabled, role.Text) == QColor(tones.muted)


def test_tones_follow_color_scheme() -> None:
    assert tones_for(Qt.ColorScheme.Dark) is DARK_TONES
    assert tones_for(Qt.ColorScheme.Light) is LIGHT_TONES
    assert tones_for(Qt.ColorScheme.Unknown) is LIGHT_TONES


@pytest.mark.parametrize("scheme", SCHEMES)
@pytest.mark.parametrize("accent", list(Accent))
def test_every_accent_is_readable(scheme: Qt.ColorScheme, accent: Accent) -> None:
    tones = tones_for(scheme, accent)
    assert tones.accent == ACCENTS[accent].accent
    assert contrast(tones.on_accent, tones.accent) >= 4.5
    assert contrast(tones.link, tones.base) >= 4.5


def test_accent_changes_only_accent_and_link() -> None:
    tones = tones_for(Qt.ColorScheme.Dark, Accent.BLUE)
    assert tones.link == ACCENTS[Accent.BLUE].link_dark
    assert tones.base == DARK_TONES.base
    assert tones.on_accent == DARK_TONES.on_accent
    assert tones_for(Qt.ColorScheme.Light, Accent.AMBER) is LIGHT_TONES


def test_every_accent_has_label() -> None:
    assert set(ACCENT_LABELS) == set(Accent) == set(ACCENTS)
