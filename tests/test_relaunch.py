"""アプリを開き直すコマンド(relaunch.py)のテスト。"""

import sys
from typing import TYPE_CHECKING

from neko_gantcha.relaunch import relaunch_command

if TYPE_CHECKING:
    import pytest


def test_relaunch_runs_module_in_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    program, args = relaunch_command(["--sample"])
    assert program == sys.executable
    assert args == ["-m", "neko_gantcha", "--sample"]


def test_relaunch_runs_exe_when_frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    program, args = relaunch_command([])
    assert program == sys.executable
    assert args == []


def test_relaunch_reuses_current_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["NekoGantcha.exe", "--x"])
    assert relaunch_command()[1] == ["--x"]
