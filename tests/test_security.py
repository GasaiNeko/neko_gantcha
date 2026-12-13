"""外から入るデータ(インポートした JSON、共有フォルダのロックファイル)への備えのテスト。"""

import os
from typing import TYPE_CHECKING

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from neko_gantcha.data import transfer
from neko_gantcha.data.lock import LOCK_FILE_NAME, read_lock
from neko_gantcha.ui.detail_panel import web_link
from neko_gantcha.ui.messages import plain_box

if TYPE_CHECKING:
    from pathlib import Path

# 入れ子が深すぎて json が読めない文字列
DEEP_JSON = "[" * 100_000


@pytest.fixture(scope="module")
def app() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    existing = QApplication.instance()
    return existing if isinstance(existing, QApplication) else QApplication([])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("https://example.com/event?id=1", "https://example.com/event?id=1"),
        (" HTTP://EXAMPLE.COM ", "http://example.com"),
        ("http://例え.jp/パス", "http://xn--r8jz45g.jp/%E3%83%91%E3%82%B9"),
    ],
)
def test_web_link_accepts_http_and_https(text: str, expected: str) -> None:
    assert web_link(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "file:///C:/Windows/System32/calc.exe",
        "C:\\Users\\Public\\tool.exe",
        "\\\\server\\share\\tool.exe",
        "javascript:alert(1)",
        "mailto:someone@example.com",
        "https:/no-host",
        "",
    ],
)
def test_web_link_rejects_other_schemes(text: str) -> None:
    assert web_link(text) is None


def test_message_box_shows_markup_as_text(app: QApplication) -> None:
    assert app is not None
    name = '<a href="file:///C:/Windows/System32/calc.exe">押す</a>'
    box = plain_box(None, "削除", f"「{name}」を削除しますか?", icon=QMessageBox.Icon.Question)
    label = box.findChild(QLabel, "qt_msgbox_label")
    assert label is not None
    assert label.textFormat() == Qt.TextFormat.PlainText
    assert box.text() == f"「{name}」を削除しますか?"


def test_deeply_nested_lock_file_is_unreadable(tmp_path: Path) -> None:
    path = tmp_path / LOCK_FILE_NAME
    path.write_text(DEEP_JSON, encoding="utf-8")
    with pytest.raises(ValueError, match="ロックファイルを読めません"):
        read_lock(path)


def test_deeply_nested_import_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "export.json"
    path.write_text(DEEP_JSON, encoding="utf-8")
    with pytest.raises(transfer.TransferError):
        transfer.read_export(path)


def test_import_file_with_bad_encoding_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "export.json"
    path.write_bytes(b"\xff\xfe{")
    with pytest.raises(transfer.TransferError):
        transfer.read_export(path)
