"""README のスクリーンショット(docs/images)を、サンプルデータで撮り直す開発用スクリプト。

実行: uv run python tools/capture_screenshots.py [出力フォルダ]   (省略時は docs/images)

偽の時計(2026-11-17 10:00)とメモリ上の DB を使うので、実データには触れない。
特定のゲームの名前を出さないよう、分類は「RPG」「パズル」「日常」にする。
実際のウィンドウを数秒だけ画面に出して撮る。
"""

import logging
import os
import sys
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from neko_gantcha import paths
from neko_gantcha.data import db
from neko_gantcha.domain.models import Event, EventRelation, Freq, Project, Theme
from neko_gantcha.services.store import AppStore, ItemKind, ItemRef
from neko_gantcha.ui.main_window import MainWindow
from neko_gantcha.ui.theme import apply_theme

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "docs" / "images"
NOW = datetime(2026, 11, 17, 10, 0)
WINDOW_WIDTH, WINDOW_HEIGHT = 1600, 900
SETTLE_MS = 250  # 画面を切り替えてから描き終わるまで待つ時間
DATA_DIR = Path("C:/NekoGantcha/data")  # ステータスバーに出すデータフォルダ(実在しなくてよい)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Categories:
    """サンプルの分類の id。

    Attributes:
        rpg: 「RPG」の id。
        puzzle: 「パズル」の id。
        life: 「日常」の id。
    """

    rpg: int
    puzzle: int
    life: int


def d(text: str) -> datetime:
    """ISO 8601 の文字列を日時にする。

    Args:
        text: `2026-11-17T10:00` の形の文字列。

    Returns:
        日時。
    """
    return datetime.fromisoformat(text)


def wait(ms: int) -> None:
    """イベントを処理しながら待つ。

    Args:
        ms: 待つ時間(ミリ秒)。
    """
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def rename_categories(store: AppStore) -> Categories:
    """初期の分類の名前を、ゲームの名前を含まない一般的な名前にする。

    Args:
        store: データ操作の窓口。

    Returns:
        分類の id。
    """
    first, second, third = store.categories()[:3]
    store.save_category(replace(first, name="RPG"))
    store.save_category(replace(second, name="パズル"))
    return Categories(first.saved_id, second.saved_id, third.saved_id)


def add_raid(store: AppStore, cats: Categories) -> int:
    """RPG の協力バトルと、その準備・期間中のタスクを作る。

    Args:
        store: データ操作の窓口。
        cats: 分類の id。

    Returns:
        ガントで選ぶタスク(ポイント集め)の id。
    """
    raid = store.save_event(
        Event(cats.rpg, "協力バトル", d("2026-11-20T19:00"), d("2026-11-27T23:59"))
    )
    before = EventRelation.BEFORE
    mat = store.add_task(
        "素材集め",
        cats.rpg,
        start_at=d("2026-11-17T00:00"),
        due_at=d("2026-11-19T12:00"),
        event_id=raid.id,
        event_relation=before,
        progress_target=300,
        progress_current=180,
    )
    team = store.add_task(
        "編成を組む",
        cats.rpg,
        start_at=d("2026-11-18T12:00"),
        due_at=d("2026-11-20T19:00"),
        event_id=raid.id,
        event_relation=before,
        priority=1,
    )
    store.add_subtask(team.saved_id, "武器の強化")
    support = store.add_subtask(team.saved_id, "サポートの育成")
    store.set_task_done(support.saved_id, done=True)
    points = store.add_task(
        "ポイント集め",
        cats.rpg,
        start_at=d("2026-11-21T00:00"),
        due_at=d("2026-11-23T23:59"),
        event_id=raid.id,
        event_relation=EventRelation.DURING,
        progress_target=1000,
        progress_current=0,
    )
    rewards = store.add_task(
        "報酬の交換",
        cats.rpg,
        start_at=d("2026-11-24T00:00"),
        due_at=d("2026-11-27T23:59"),
        event_id=raid.id,
        event_relation=EventRelation.DURING,
    )
    store.add_dependency(mat.saved_id, points.saved_id)
    store.add_dependency(team.saved_id, points.saved_id)
    store.add_dependency(points.saved_id, rewards.saved_id)
    return points.saved_id


def add_puzzle_event(store: AppStore, cats: Categories) -> None:
    """パズルの期間限定イベントと、そのタスクを作る。予定が食い違う前後関係の例も入れる。

    Args:
        store: データ操作の窓口。
        cats: 分類の id。
    """
    limited = store.save_event(
        Event(cats.puzzle, "期間限定イベント", d("2026-11-13T15:00"), d("2026-11-24T14:59"))
    )
    during = EventRelation.DURING
    story = store.add_task(
        "ストーリーを読む",
        cats.puzzle,
        event_id=limited.id,
        event_relation=during,
        start_at=d("2026-11-13T15:00"),
        due_at=d("2026-11-16T23:00"),
    )
    store.set_task_done(story.saved_id, done=True)
    hard = store.add_task(
        "高難度をクリア",
        cats.puzzle,
        event_id=limited.id,
        event_relation=during,
        start_at=d("2026-11-16T00:00"),
        due_at=d("2026-11-21T23:59"),
    )
    shop = store.add_task(
        "交換所を回す",
        cats.puzzle,
        event_id=limited.id,
        event_relation=during,
        start_at=d("2026-11-18T00:00"),
        due_at=d("2026-11-24T14:59"),
        progress_target=5,
        progress_current=2,
    )
    store.add_dependency(hard.saved_id, shop.saved_id)  # 赤い矢印になる
    store.save_event(
        Event(cats.puzzle, "復刻イベント", d("2026-11-26T15:00"), d("2026-12-03T14:59"))
    )
    store.save_event(Event(cats.rpg, "ランキング戦", d("2026-11-30T17:00"), d("2026-12-06T23:59")))


def add_routines(store: AppStore, cats: Categories) -> None:
    """日課・週課・月課を作る。

    Args:
        store: データ操作の窓口。
        cats: 分類の id。
    """
    daily = store.add_task("デイリーミッション", cats.rpg, freq=Freq.DAILY)
    store.set_task_done(daily.saved_id, done=True)
    store.add_task("協力バトルに参加", cats.rpg, freq=Freq.DAILY, progress_target=3)
    store.add_task("デイリー周回", cats.puzzle, freq=Freq.DAILY)
    store.add_task("ウィークリーミッション", cats.rpg, freq=Freq.WEEKLY)
    store.add_task("ショップの月替わり交換", cats.rpg, freq=Freq.MONTHLY)


def add_project(store: AppStore, cats: Categories) -> None:
    """プロジェクトと、その前後関係つきのタスクを作る。

    Args:
        store: データ操作の窓口。
        cats: 分類の id。
    """
    project = store.save_project(
        Project(cats.rpg, "キャラの限界突破", goal="年内に2人", target_date=d("2026-12-06").date())
    )
    gather = store.add_task(
        "素材をそろえる",
        cats.rpg,
        project_id=project.id,
        progress_target=10,
        progress_current=6,
        start_at=d("2026-11-18T00:00"),
        due_at=d("2026-11-26T23:59"),
    )
    quest = store.add_task(
        "強化クエストに挑む",
        cats.rpg,
        project_id=project.id,
        start_at=d("2026-11-27T00:00"),
        due_at=d("2026-12-03T23:59"),
    )
    store.add_dependency(gather.saved_id, quest.saved_id)


def add_life(store: AppStore, cats: Categories) -> None:
    """日常のタスクを作る。

    Args:
        store: データ操作の窓口。
        cats: 分類の id。
    """
    store.add_task("買い出し", cats.life, due_at=d("2026-11-18T18:00"))
    store.add_task(
        "美容院", cats.life, start_at=d("2026-11-19T14:00"), due_at=d("2026-11-19T15:30")
    )
    store.add_task(
        "ゲーム配信を見る",
        cats.life,
        start_at=d("2026-11-21T20:00"),
        due_at=d("2026-11-21T21:00"),
    )
    store.add_task("部屋の掃除", cats.life)


def build_sample(store: AppStore) -> int:
    """サンプルデータを作る。

    Args:
        store: データ操作の窓口。

    Returns:
        ガントで選ぶタスクの id。
    """
    cats = rename_categories(store)
    points = add_raid(store, cats)
    add_puzzle_event(store, cats)
    add_routines(store, cats)
    add_project(store, cats)
    add_life(store, cats)
    return points


def shot(widget: QWidget, out: Path, name: str) -> None:
    """描き終わるのを待ってから、ウィジェットを PNG に保存する。

    Args:
        widget: 撮るウィジェット。
        out: 出力フォルダ。
        name: ファイル名(拡張子なし)。
    """
    wait(SETTLE_MS)
    path = out / f"{name}.png"
    widget.grab().save(str(path))
    logger.info("保存しました: %s", path)


def capture(window: MainWindow, store: AppStore, *, points: int, out: Path) -> None:
    """README に使う5枚を撮る。

    Args:
        window: メインウィンドウ。
        store: データ操作の窓口。
        points: ガントで選ぶタスクの id。
        out: 出力フォルダ。
    """
    store.select(None)
    window.tabs.setCurrentWidget(window.todo_view)
    shot(window, out, "todo_dark")

    window.tabs.setCurrentWidget(window.calendar_view)
    shot(window, out, "calendar_month_dark")
    window.calendar_view.set_mode("week")
    shot(window, out, "calendar_week_dark")
    window.calendar_view.set_mode("month")

    window.tabs.setCurrentWidget(window.gantt_view)
    store.select(ItemRef(ItemKind.TASK, points))
    shot(window, out, "gantt_dark")

    store.set_theme(Theme.LIGHT)
    shot(window, out, "gantt_light")


def main() -> int:
    """サンプルデータでアプリを開き、スクリーンショットを撮る。

    Returns:
        終了コード。
    """
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    out.mkdir(parents=True, exist_ok=True)
    # 画面の拡大率によらず、同じ大きさの画像にする
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
    app = QApplication([])
    qss = paths.resource_path("ui", "resources", "style.qss")
    app.setStyleSheet(qss.read_text(encoding="utf-8"))
    conn = db.open_database(":memory:")
    try:
        store = AppStore(conn, lambda: NOW)
        apply_theme(Theme.DARK)
        points = build_sample(store)
        window = MainWindow(store, DATA_DIR)
        window.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
        window.show()
        wait(SETTLE_MS * 3)
        capture(window, store, points=points, out=out)
        window.close()
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    sys.exit(main())
