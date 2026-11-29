from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from config import settings as settings_module
from config.celery import app as celery_app

OUR_APPS = [
    "common",
    "accounts",
    "courses",
    "notifications",
    "applications",
    "exports",
    "portal",
    "backoffice",
    "demo",
]


def test_time_zone_is_seoul():
    assert settings.TIME_ZONE == "Asia/Seoul"
    assert settings.USE_TZ is True
    assert settings.CELERY_TIMEZONE == "Asia/Seoul"


def test_business_settings_have_documented_values():
    assert settings.CONTACT_NOTICE_SEND_HOUR == 8
    assert settings.CONTACT_NOTICE_MAX_ATTEMPTS == 3
    assert settings.MANUAL_NOTICE_DAILY_LIMIT == 3
    assert settings.MANUAL_NOTICE_BULK_LIMIT == 100
    assert settings.SHEETS_EXPORT_MAX_ROWS == 5000
    assert settings.EXPORT_STALE_MINUTES == 10
    assert settings.APPLICATION_THROTTLE_RATE == "300/hour"


def test_env_list_splits_and_drops_blanks(monkeypatch):
    monkeypatch.setenv("SAMPLE_HOSTS", "a.com, b.com,,")
    assert settings_module.env_list("SAMPLE_HOSTS") == ["a.com", "b.com"]
    monkeypatch.delenv("SAMPLE_HOSTS")
    assert settings_module.env_list("SAMPLE_HOSTS", "x,y") == ["x", "y"]


def test_env_bool_and_env_int_parse_values(monkeypatch):
    for value in ("1", "true", "YES"):
        monkeypatch.setenv("SAMPLE_FLAG", value)
        assert settings_module.env_bool("SAMPLE_FLAG") is True
    for value in ("0", "", "no"):
        monkeypatch.setenv("SAMPLE_FLAG", value)
        assert settings_module.env_bool("SAMPLE_FLAG") is False

    monkeypatch.setenv("SAMPLE_NUMBER", "42")
    assert settings_module.env_int("SAMPLE_NUMBER", 1) == 42
    monkeypatch.setenv("SAMPLE_NUMBER", "")
    assert settings_module.env_int("SAMPLE_NUMBER", 7) == 7
    monkeypatch.setenv("SAMPLE_NUMBER", "many")
    with pytest.raises(ImproperlyConfigured):
        settings_module.env_int("SAMPLE_NUMBER", 1)


def test_database_name_follows_folder_name():
    name = settings_module.database_name_for_tests(Path("/x/awesomeschool_submission-track-a"))
    assert name == "test_awesomeschool_submission_track_a"
    assert len(settings_module.database_name_for_tests(Path("/x/" + "a" * 200))) <= 63
    assert settings.DATABASES["default"]["TEST"]["NAME"] == settings_module.database_name_for_tests(
        settings.BASE_DIR
    )


def test_installed_apps_are_nine_apps_without_admin():
    for app in OUR_APPS:
        assert app in settings.INSTALLED_APPS
    assert "django.contrib.admin" not in settings.INSTALLED_APPS


def test_queue_publish_is_intercepted(queued_tasks):
    @celery_app.task(name="tests.sample_task")
    def sample_task(number):
        return number

    sample_task.delay(1)

    assert queued_tasks == [("tests.sample_task", (1,), {})]
