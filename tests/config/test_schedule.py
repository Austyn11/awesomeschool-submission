from pathlib import Path

from celery.schedules import crontab
from django.conf import settings

from config.celery import app

PENDING_FILES = [
    settings.BASE_DIR / "tests/notifications/pending_tasks.txt",
    settings.BASE_DIR / "tests/exports/pending_tasks.txt",
]


def pending_names() -> set[str]:
    """갈래가 아직 구현하지 않은 작업의 이름. 구현하면 그 줄을 지운다."""
    names = set()
    for path in PENDING_FILES:
        names |= {line.strip() for line in Path(path).read_text().splitlines() if line.strip()}
    return names


def scheduled_names() -> set[str]:
    return {entry["task"] for entry in app.conf.beat_schedule.values()}


def registered_names() -> set[str]:
    app.loader.import_default_modules()
    app.autodiscover_tasks(force=True)
    return set(app.tasks)


def test_ops02_every_scheduled_task_is_registered_or_pending():
    assert scheduled_names()
    missing = scheduled_names() - registered_names() - pending_names()
    assert missing == set()


def test_ops02_pending_names_are_not_registered():
    # 작업을 구현하고 pending_tasks.txt의 줄을 지우지 않으면 여기서 걸린다.
    assert pending_names() & registered_names() == set()


def test_ops02_pending_names_are_all_scheduled():
    assert pending_names() - scheduled_names() == set()


def test_schedule_runs_both_tasks_every_ten_minutes():
    schedule = app.conf.beat_schedule
    assert {entry["task"] for entry in schedule.values()} == {
        "applications.dispatch_contact_notices",
        "exports.fail_stale_jobs",
    }
    for entry in schedule.values():
        assert entry["schedule"] == crontab(minute="*/10")
    assert app.conf.timezone == "Asia/Seoul"
