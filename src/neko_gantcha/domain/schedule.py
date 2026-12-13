"""タスクの実効開始・期限の解決と、繰り返しの有効期間の判定。"""

from typing import TYPE_CHECKING

from neko_gantcha.domain.models import EventRelation

if TYPE_CHECKING:
    from datetime import datetime

    from neko_gantcha.domain.models import Event, Recurrence, Task


def _linked_event(task: Task, event: Event | None) -> Event | None:
    """タスクに紐付くイベント。event が別物なら無視する。

    Returns:
        紐付くイベント。紐付いていなければ None。
    """
    if event is None or task.event_id is None or task.event_relation is None:
        return None
    if event.id != task.event_id:
        return None
    return event


def effective_range(task: Task, event: Event | None) -> tuple[datetime | None, datetime | None]:
    """タスクの実効的な(開始, 期限)を返す。

    - during: 日付未指定の側はイベントの開始・終了を使う。
    - before: 期限は常にイベントの開始日時。
    イベントの日程はここで毎回参照するので、日程を変えるとタスクも追従する。

    Args:
        task: 対象のタスク。
        event: タスクに紐付くイベント。なければ None。

    Returns:
        (開始, 期限)。どちらも決まらなければ None。
    """
    linked = _linked_event(task, event)
    if linked is None:
        return task.start_at, task.due_at
    if task.event_relation is EventRelation.DURING:
        return task.start_at or linked.start_at, task.due_at or linked.end_at
    return task.start_at, linked.start_at


def is_recurrence_active(recurrence: Recurrence, now: datetime, event: Event | None) -> bool:
    """繰り返しタスクが now の時点で ToDo に出る対象か。

    イベント限定の繰り返しは、そのイベントの開催中だけ有効。
    紐付くイベントが渡されなかった場合は無効として扱う。

    Args:
        recurrence: 繰り返しの設定。
        now: 現在の日時。
        event: 繰り返しが限定されるイベント。なければ None。

    Returns:
        有効期間の中にあれば True。
    """
    if recurrence.active_from is not None and now < recurrence.active_from:
        return False
    if recurrence.active_until is not None and now >= recurrence.active_until:
        return False
    if recurrence.event_id is None:
        return True
    return (
        event is not None
        and event.id == recurrence.event_id
        and event.start_at <= now < event.end_at
    )
