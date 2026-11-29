"""로그와 오류에 신청자의 이름, 이메일, 주소가 없다(docs/spec.md 5절)."""

import logging
from datetime import date

import pytest
import time_machine

from applications.models import ContactNotice
from applications.services import (
    create_application,
    delete_application,
    request_manual_notice,
    request_manual_notices,
    update_application,
)
from common.errors import ValidationFailed
from tests.factories import kst, make_course

pytestmark = pytest.mark.django_db

PRIVATE = [
    "김비밀",
    "박비밀",
    "secret@example.com",
    "changed@example.com",
    "서울시 비밀로 1",
    "부산시 비밀로 2",
]


def test_data02_service_logs_contain_no_personal_data(staff, caplog):
    caplog.set_level(logging.DEBUG)
    course = make_course()

    with time_machine.travel(kst(2026, 3, 10), tick=False):
        application = create_application(
            course_slug=course.slug,
            name="김비밀",
            email="secret@example.com",
            address="서울시 비밀로 1",
            contact_date=date(2026, 3, 12),
            consented=True,
        )
        update_application(
            application_id=application.pk,
            actor=staff,
            changes={
                "name": "박비밀",
                "email": "changed@example.com",
                "address": "부산시 비밀로 2",
                "contact_date": date(2026, 3, 13),
                "status": "reviewing",
            },
            note="전화로 확인함",
        )
        request_manual_notice(application_id=application.pk, actor=staff)
        ContactNotice.objects.get(kind="manual").record_failure("SMTPRecipientsRefused")
        request_manual_notices(application_ids=[application.pk, 999_999], actor=staff)
        delete_application(application_id=application.pk, actor=staff)

    messages = [record.getMessage() for record in caplog.records]
    ours = [record for record in caplog.records if record.name.startswith("applications")]
    # 쓰기마다 로그가 한 줄씩 남는다. 검사할 것이 있다는 뜻이다.
    assert len(ours) >= 6
    for record, message in zip(caplog.records, messages, strict=True):
        text = f"{message} {record.args!r}"
        for private in PRIVATE:
            assert private not in text, record.name
    assert "전화로 확인함" not in " ".join(messages)


def test_data02_validation_errors_do_not_echo_input():
    course = make_course()
    values = {
        "course_slug": course.slug,
        "name": "김비밀",
        "email": "secret@example.com",
        "address": "서울시 비밀로 1",
        "consented": True,
    }
    with time_machine.travel(kst(2026, 3, 10), tick=False):
        create_application(**values, contact_date=date(2026, 3, 12))
        with pytest.raises(ValidationFailed) as caught:
            create_application(**values, contact_date=date(2026, 3, 1))

    text = repr(caught.value.errors) + str(caught.value)
    assert set(caught.value.errors) == {"email", "contact_date"}
    for private in PRIVATE:
        assert private not in text
