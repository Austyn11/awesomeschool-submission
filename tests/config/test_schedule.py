from celery.schedules import crontab

from config.celery import app


def scheduled_names() -> set[str]:
    return {entry["task"] for entry in app.conf.beat_schedule.values()}


def registered_names() -> set[str]:
    app.loader.import_default_modules()
    app.autodiscover_tasks(force=True)
    return set(app.tasks)


def test_ops02_every_scheduled_task_is_registered():
    assert scheduled_names()
    assert scheduled_names() - registered_names() == set()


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
