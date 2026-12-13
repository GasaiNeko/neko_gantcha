"""データフォルダのロック(domain/lock.py、data/lock.py)のテスト。"""

import json
from dataclasses import replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from neko_gantcha.data.lock import LOCK_FILE_NAME, DataLock, current_owner, read_lock
from neko_gantcha.domain.lock import STALE_AFTER, LockOwner

if TYPE_CHECKING:
    from pathlib import Path

NOW = datetime(2026, 12, 14, 12, 0)


def owner(user: str, now: datetime = NOW) -> LockOwner:
    return LockOwner(
        host="PC-1", user=user, pid=100, token=f"token-{user}", started_at=now, heartbeat_at=now
    )


def test_owner_round_trips_through_dict() -> None:
    first = owner("alice")
    assert LockOwner.from_dict(json.loads(json.dumps(first.to_dict()))) == first
    assert first.label == "alice(PC-1)"


def test_owner_from_broken_dict_raises() -> None:
    with pytest.raises(TypeError, match="ロックファイル"):
        LockOwner.from_dict({"host": "PC-1"})


def test_stale_after_heartbeat_stops() -> None:
    first = owner("alice")
    assert not first.is_stale(NOW + STALE_AFTER)
    assert first.is_stale(NOW + STALE_AFTER + timedelta(seconds=1))
    assert not first.beat(NOW + STALE_AFTER).is_stale(NOW + STALE_AFTER * 2)


def test_current_owner_has_unique_token() -> None:
    assert current_owner(NOW).token != current_owner(NOW).token


def test_first_acquires_and_second_sees_holder(tmp_path: Path) -> None:
    alice = DataLock(tmp_path, owner("alice"))
    bob = DataLock(tmp_path, owner("bob"))
    assert alice.try_acquire(NOW) is None
    holder = bob.try_acquire(NOW + timedelta(minutes=1))
    assert holder is not None
    assert holder.user == "alice"
    assert read_lock(tmp_path / LOCK_FILE_NAME) == alice.owner


def test_release_lets_next_acquire(tmp_path: Path) -> None:
    alice = DataLock(tmp_path, owner("alice"))
    bob = DataLock(tmp_path, owner("bob"))
    alice.try_acquire(NOW)
    alice.release()
    assert not (tmp_path / LOCK_FILE_NAME).exists()
    assert bob.try_acquire(NOW) is None


def test_release_keeps_someone_elses_lock(tmp_path: Path) -> None:
    alice = DataLock(tmp_path, owner("alice"))
    bob = DataLock(tmp_path, owner("bob"))
    alice.try_acquire(NOW)
    bob.release()
    assert (tmp_path / LOCK_FILE_NAME).exists()


def test_stale_lock_is_taken_over(tmp_path: Path) -> None:
    alice = DataLock(tmp_path, owner("alice"))
    bob = DataLock(tmp_path, owner("bob"))
    alice.try_acquire(NOW)
    later = NOW + STALE_AFTER + timedelta(minutes=1)
    assert bob.try_acquire(later) is None
    assert bob.holder() == bob.owner
    # 取り上げられた側は、ハートビートの更新でロックを失ったことに気づく
    assert not alice.refresh(later)


def test_heartbeat_keeps_lock_alive(tmp_path: Path) -> None:
    alice = DataLock(tmp_path, owner("alice"))
    bob = DataLock(tmp_path, owner("bob"))
    alice.try_acquire(NOW)
    later = NOW + STALE_AFTER + timedelta(minutes=1)
    assert alice.refresh(later - timedelta(minutes=1))
    assert bob.try_acquire(later) is not None


def test_unreadable_lock_is_not_taken(tmp_path: Path) -> None:
    (tmp_path / LOCK_FILE_NAME).write_text("{壊れている", encoding="utf-8")
    bob = DataLock(tmp_path, owner("bob"))
    holder = bob.try_acquire(NOW)
    assert holder is not None
    assert holder.user == "不明"
    bob.force_acquire(NOW)
    assert bob.holder() == bob.owner


def test_force_acquire_replaces_live_lock(tmp_path: Path) -> None:
    alice = DataLock(tmp_path, owner("alice"))
    bob = DataLock(tmp_path, owner("bob"))
    alice.try_acquire(NOW)
    bob.force_acquire(NOW)
    assert bob.holder() == replace(bob.owner)
    assert not alice.refresh(NOW)
