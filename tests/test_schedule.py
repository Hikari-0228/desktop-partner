from datetime import datetime, timedelta

from partner.schedule import Item, Timer, collect_due, next_time

NOW = datetime(2027, 1, 31, 9, 0)


def test_paused_timer_does_not_ring():
    timer = Timer.start("茶", 1, NOW)
    timer.toggle(NOW + timedelta(seconds=20))  # 剩 40 秒時暫停
    later = NOW + timedelta(hours=1)
    assert collect_due([], [timer], later) == []
    timer.toggle(later)
    timers = [timer]
    assert collect_due([], timers, later + timedelta(seconds=39)) == []
    assert collect_due([], timers, later + timedelta(seconds=40)) == [("timer", "時間到", "茶")]
    assert timers == []


def test_reminder_only_once():
    items = [Item("喝水", at=NOW)]
    assert collect_due(items, [], NOW - timedelta(seconds=1)) == []
    assert collect_due(items, [], NOW) == [("todo", "待辦提醒", "喝水")]
    assert collect_due(items, [], NOW + timedelta(hours=1)) == []


def test_missed_reminder_is_labelled():
    assert collect_due([Item("a", at=NOW)], [], NOW + timedelta(hours=1))[0][1] == "錯過的提醒"


def test_monthly_uses_last_day_of_short_month():
    assert next_time(NOW, "monthly", NOW) == datetime(2027, 2, 28, 9, 0)
    assert next_time(NOW, "monthly", datetime(2027, 3, 1)) == datetime(2027, 3, 31, 9, 0)


def test_repeating_todo_moves_to_the_future():
    item = Item("吃藥", at=NOW, repeat="daily", notified=True)
    item.toggle(datetime(2027, 2, 3, 10, 0))
    assert item.at == datetime(2027, 2, 4, 9, 0)
    assert not item.done and not item.notified
