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
    assert settings.SHEETS_EXPORT_MAX_ROWS == 2000
    assert settings.EXPORT_STALE_MINUTES == 2
    assert settings.APPLICATION_THROTTLE_RATE == "100/hour"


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


def _load_settings(**env):
    """새 프로세스에서 설정을 읽는다. 이 프로세스의 설정은 이미 읽혀 있다."""
    import os
    import subprocess
    import sys

    clean = {key: value for key, value in os.environ.items() if key != "DJANGO_SECRET_KEY"}
    return subprocess.run(
        [sys.executable, "-c", "import django; django.setup()"],
        cwd=settings.BASE_DIR,
        env={**clean, "DJANGO_SETTINGS_MODULE": "config.settings", **env},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("env", [{}, {"DJANGO_SECRET_KEY": ""}])
def test_settings_refuse_to_load_without_secret_key(env):
    # 저장소에 공개된 기본값으로 조용히 뜨지 않는다. 그 값을 아는 사람은 세션을 위조할 수 있다.
    result = _load_settings(**env)

    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert "DJANGO_SECRET_KEY" in result.stderr


def test_settings_load_with_secret_key():
    result = _load_settings(DJANGO_SECRET_KEY="any-value-for-this-test")

    assert result.returncode == 0, result.stderr


def _mail_settings(**env):
    """새 프로세스에서 읽은 메일 설정. 비밀번호는 값이 아니라 길이만 낸다."""
    import json
    import os
    import subprocess
    import sys

    # make가 .env의 값을 넘긴다. 이 테스트가 보려는 값만 남긴다.
    clean = {key: value for key, value in os.environ.items() if not key.startswith("EMAIL_")}
    code = (
        "import django, json; django.setup(); from django.conf import settings as s; "
        "print(json.dumps([s.EMAIL_HOST, s.EMAIL_PORT, s.EMAIL_USE_TLS, s.EMAIL_HOST_USER, "
        "len(s.EMAIL_HOST_PASSWORD)]))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=settings.BASE_DIR,
        env={**clean, "DJANGO_SETTINGS_MODULE": "config.settings", **env},
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_mail_goes_to_local_mailbox_without_login_by_default():
    # 계정을 주지 않으면 로그인도 암호화도 없이 로컬의 가짜 메일함으로 보낸다.
    assert _mail_settings() == ["localhost", 1025, False, "", 0]


def test_mail_server_account_comes_from_environment():
    # 실제 메일 서버로 보내려면 계정과 암호화를 환경변수로 준다(docs/spec.md 8절).
    values = _mail_settings(
        EMAIL_HOST="smtp.example.com",
        EMAIL_PORT="587",
        EMAIL_USE_TLS="1",
        EMAIL_HOST_USER="sender@example.com",
        EMAIL_HOST_PASSWORD="sixteen-letters!",
    )

    assert values == ["smtp.example.com", 587, True, "sender@example.com", 16]
