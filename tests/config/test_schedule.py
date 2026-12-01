from pathlib import Path

from celery.schedules import crontab
from django.conf import settings

from config.celery import app

PENDING_FILES = [
    settings.BASE_DIR / "tests/notifications/pending_tasks.txt",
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


def test_schedule_runs_notice_dispatch_every_ten_minutes():
    schedule = app.conf.beat_schedule
    assert {entry["task"] for entry in schedule.values()} == {
        "applications.dispatch_contact_notices",
    }
    for entry in schedule.values():
        assert entry["schedule"] == crontab(minute="*/10")
    assert app.conf.timezone == "Asia/Seoul"


def test_mail05_piled_up_dispatch_runs_expire_after_one_period():
    # 워커가 멈춘 동안 쌓인 넘기기 작업은 버린다. 최신 하나가 같은 일을 한다.
    entry = app.conf.beat_schedule["dispatch-contact-notices"]
    assert entry["options"] == {"expires": 600}
