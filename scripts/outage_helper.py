"""장애 시나리오 확인(scripts/check_outage.sh)이 컨테이너 안에서 부르는 도우미.

web 컨테이너에서 `python scripts/outage_helper.py <명령> ...`으로 실행한다. 결과는 한 줄의
JSON이다. 번호와 상태만 싣고 이름, 이메일, 주소는 싣지 않는다.

확인용 도구다. 앱의 코드가 아니므로 날짜를 옮길 때 신청의 행을 직접 고친다(`shift`).
서비스는 지난 날짜의 신청을 만들 수 없는데, "발송 작업이 돌지 않은 채 날짜를 넘긴 상태"를
만들려면 그 값이 필요하다. 그 밖의 쓰기는 모두 서비스와 뷰를 거친다.
"""

import json
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.test import Client  # noqa: E402
from django.urls import reverse  # noqa: E402
from django.utils import timezone  # noqa: E402

from applications import selectors, services, tasks  # noqa: E402
from applications.models import Application, ContactNotice  # noqa: E402

COURSE_SLUG = "ai-literacy-basics"
STAFF_EMAIL = "kim.manager@example.com"


def _email(tag: str) -> str:
    return f"outage-{tag}@example.com"


def _staff():
    return get_user_model().objects.get(email=STAFF_EMAIL)


def _client() -> Client:
    # 허용 호스트 검사를 통과하도록 localhost로 부른다.
    return Client(HTTP_HOST="localhost")


def guard() -> dict:
    """메일이 어디로 가는지와 지금의 시각. 스크립트가 시작 전에 확인한다."""
    return {
        "email_host": settings.EMAIL_HOST,
        "has_mail_account": bool(settings.EMAIL_HOST_USER),
        "hour": timezone.localtime().hour,
    }


def new(tag: str, offset: str | None = None) -> dict:
    """서비스로 신청을 만든다. offset을 주면 연락 가능 날짜를 오늘+offset으로 옮긴다."""
    today = timezone.localdate()
    application = services.create_application(
        course_slug=COURSE_SLUG,
        name="장애 확인",
        email=_email(tag),
        address="확인용 주소",
        contact_date=today + timedelta(days=1),
        consented=True,
    )
    if offset is not None:
        target = today + timedelta(days=int(offset))
        Application.objects.filter(pk=application.pk).update(contact_date=target)
        ContactNotice.objects.filter(application_id=application.pk).update(target_date=target)
    return {"id": application.pk}


def post(tag: str) -> dict:
    """공개 API로 접수한다."""
    response = _client().post(
        reverse("api-application-create"),
        data=json.dumps(
            {
                "course": COURSE_SLUG,
                "name": "장애 확인",
                "email": _email(tag),
                "address": "확인용 주소",
                "contact_date": str(timezone.localdate() + timedelta(days=1)),
                "consented": True,
            }
        ),
        content_type="application/json",
    )
    # 공개 API의 응답에는 신청 번호가 없다. 확인에 쓸 번호는 받는 주소로 찾는다.
    created = Application.objects.filter(email=_email(tag)).values_list("pk", flat=True).first()
    return {"status": response.status_code, "id": created}


def manual_service(application_id: str) -> dict:
    """서비스로 수동 발송을 요청한다. 대기 기록만 생기고 큐에는 들어가지 않는다."""
    notice = services.request_manual_notice(application_id=int(application_id), actor=_staff())
    return {"notice": notice.pk}


def manual_view(application_id: str) -> dict:
    """담당자로 로그인해 뷰로 수동 발송을 요청한다. 뷰가 저장 뒤에 바로 큐에 넣는다."""
    client = _client()
    client.force_login(_staff())
    started = time.monotonic()
    response = client.post(
        reverse("api-manage-application-notice", args=[int(application_id)]),
        data="{}",
        content_type="application/json",
    )
    return {"status": response.status_code, "seconds": round(time.monotonic() - started, 1)}


def enqueue(notice_id: str, times: str) -> dict:
    """같은 기록의 발송 작업을 큐에 여러 번 넣는다."""
    for _ in range(int(times)):
        tasks.send_contact_notice.apply_async(args=[int(notice_id)])
    return {"queued": int(times)}


def state(application_id: str) -> dict:
    """신청의 안내 기록과 화면에 보일 안내 메일의 값."""
    application = selectors.get_application(int(application_id))
    notices = [
        {
            "id": notice.pk,
            "kind": notice.kind,
            "status": notice.status,
            "attempts": notice.attempts,
            "error": notice.error_kind,
        }
        for notice in ContactNotice.objects.filter(application_id=application.pk).order_by("id")
    ]
    return {"notice_state": selectors.notice_state(application), "notices": notices}


COMMANDS = {
    "guard": guard,
    "new": new,
    "post": post,
    "manual-service": manual_service,
    "manual-view": manual_view,
    "enqueue": enqueue,
    "state": state,
}

if __name__ == "__main__":
    print(json.dumps(COMMANDS[sys.argv[1]](*sys.argv[2:]), ensure_ascii=False))
