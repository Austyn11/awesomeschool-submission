"""Celery 앱과 정기 작업의 스케줄."""

import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# 언제 보낼지는 스케줄이 아니라 대상 조회가 정한다. 발송 작업은 종일 10분마다 돌고,
# 자동 안내는 조회가 08시 이후에만 집는다. 스케줄러(beat)는 하나만 실행한다.
app.conf.beat_schedule = {
    "dispatch-contact-notices": {
        "task": "applications.dispatch_contact_notices",
        "schedule": crontab(minute="*/10"),
        # 워커가 멈춘 동안 쌓인 작업은 버린다. 주기와 같은 시간이 지나면 다음 것이 같은
        # 일을 한다.
        "options": {"expires": 600},
    },
}
