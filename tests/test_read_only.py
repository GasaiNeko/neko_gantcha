"""読み取り専用で開いたとき(共有フォルダでほかの人が編集中)のテスト。"""

import shutil
import sqlite3
from typing import TYPE_CHECKING

import pytest
from conftest import Recorder

from neko_gantcha.data import db
from neko_gantcha.data.lock import DataLock, current_owner
from neko_gantcha.domain.models import Accent, Theme
from neko_gantcha.services.sharing import LockKeeper
from neko_gantcha.services.store import AppStore, ItemKind, ItemRef, ReadOnlyError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from conftest import Clock


@pytest.fixture
def db_file(tmp_path: Path) -> Path:
    path = tmp_path / "neko_gantcha.db"
    db.open_database(path).close()
    return path


@pytest.fixture
def writer(db_file: Path, clock: Clock) -> Iterator[AppStore]:
    conn = db.open_database(db_file)
    yield AppStore(conn, clock)
    conn.close()


@pytest.fixture
def reader(db_file: Path, clock: Clock) -> Iterator[AppStore]:
    conn = db.open_read_only(db_file)
    store = AppStore(conn, clock)
    store.enter_read_only("alice(PC-1)")
    yield store
    conn.close()


def test_read_only_connection_rejects_writes(db_file: Path) -> None:
    conn = db.open_read_only(db_file)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("INSERT INTO app_settings (key, value) VALUES ('x', 'y')")
    conn.close()


def test_read_only_needs_existing_database(tmp_path: Path) -> None:
    with pytest.raises(db.MigrationError, match="まだありません"):
        db.open_read_only(tmp_path / "missing.db")
    assert not (tmp_path / "missing.db").exists()


def test_read_only_needs_same_schema_version(tmp_path: Path) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    first = min(db.default_migrations_dir().glob("001_*.sql"))
    shutil.copy(first, migrations / first.name)
    path = tmp_path / "old.db"
    db.open_database(path, migrations).close()
    with pytest.raises(db.MigrationError, match="バージョンが違います"):
        db.open_read_only(path)


def test_store_blocks_writes_when_read_only(reader: AppStore) -> None:
    assert reader.read_only
    assert reader.editor == "alice(PC-1)"
    category = reader.categories()[0].saved_id
    with pytest.raises(ReadOnlyError):
        reader.add_task("デイリーミッション", category)
    with pytest.raises(ReadOnlyError):
        reader.delete_category(category)
    assert reader.tasks() == []


def test_settings_change_only_for_this_session(reader: AppStore, writer: AppStore) -> None:
    reader.set_theme(Theme.DARK)
    assert reader.theme() == Theme.DARK
    assert writer.theme() == Theme.SYSTEM  # DB には書かない
    reader.set_accent(Accent.PURPLE)
    assert reader.accent() == Accent.PURPLE
    assert writer.accent() == Accent.AMBER


def test_read_only_skips_auto_backup(reader: AppStore, tmp_path: Path) -> None:
    assert reader.auto_backup(tmp_path / "backup") is None


def test_enter_read_only_notifies(writer: AppStore) -> None:
    changed = Recorder(writer.read_only_changed)
    writer.enter_read_only("bob(PC-2)")
    assert writer.read_only
    assert changed.count == 1
    with pytest.raises(ReadOnlyError):
        writer.add_task("編成の更新", writer.categories()[0].saved_id)


def test_reader_sees_writer_changes(reader: AppStore, writer: AppStore) -> None:
    tasks = Recorder(reader.tasks_changed)
    assert not reader.check_external_changes()
    task = writer.add_task("ガチャ石の回収", writer.categories()[0].saved_id)
    assert reader.check_external_changes()
    assert tasks.count == 1
    assert [t.title for t in reader.tasks()] == ["ガチャ石の回収"]
    assert not reader.check_external_changes()  # 変わっていなければ描き直さない

    # 選んでいた項目がほかの人に消されたら、選択を外す
    reader.select(ItemRef(ItemKind.TASK, task.saved_id))
    writer.delete_task(task.saved_id)
    assert reader.check_external_changes()
    assert reader.selected is None


def test_editor_left_is_reported_once(reader: AppStore) -> None:
    changed = Recorder(reader.read_only_changed)
    reader.mark_editor_left()
    reader.mark_editor_left()
    assert reader.editor_left
    assert changed.count == 1


def test_keeper_switches_to_read_only_when_lock_is_taken(
    db_file: Path, writer: AppStore, clock: Clock
) -> None:
    folder = db_file.parent
    mine = DataLock(folder, current_owner(clock()))
    assert mine.try_acquire(clock()) is None
    keeper = LockKeeper(writer, mine)
    keeper.beat()
    assert not writer.read_only
    # ほかの人が「編集中の印を消して開く」を選んだ
    other = DataLock(folder, current_owner(clock()))
    other.force_acquire(clock())
    keeper.beat()
    assert writer.read_only
    assert writer.editor == other.owner.label
    keeper.stop()  # 読み取り専用になったら、ほかの人のロックは消さない
    assert other.holder() == other.owner


def test_keeper_reports_when_editor_leaves(db_file: Path, reader: AppStore, clock: Clock) -> None:
    folder = db_file.parent
    editor = DataLock(folder, current_owner(clock()))
    editor.try_acquire(clock())
    keeper = LockKeeper(reader, DataLock(folder, current_owner(clock())))
    keeper.poll()
    assert not reader.editor_left
    editor.release()
    keeper.poll()
    assert reader.editor_left


def test_keeper_releases_lock_on_stop(db_file: Path, writer: AppStore, clock: Clock) -> None:
    lock = DataLock(db_file.parent, current_owner(clock()))
    lock.try_acquire(clock())
    LockKeeper(writer, lock).stop()
    assert lock.holder() is None
