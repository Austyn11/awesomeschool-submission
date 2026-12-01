"""샘플 데이터 명령(docs/spec.md 11절)."""

from datetime import date
from pathlib import Path

import pytest
from django.core import mail
from django.core.management import call_command

from accounts.models import User
from applications.models import Application, ApplicationStatusLog, ContactNotice, failure_tone_of
from applications.selectors import contact_notices_due_for_sending, list_applications
from applications.services import update_application
from courses.models import Course, CurriculumItem
from demo.management.commands.seed_demo import SAMPLE_COUNT, SAMPLE_EMAILS, STAFF_EMAILS
from tests.factories import kst, make_application

pytestmark = pytest.mark.django_db

TODAY = date(2026, 3, 10)


def seed(*arguments):
    call_command("seed_demo", *arguments)


def samples():
    return Application.objects.filter(email__in=SAMPLE_EMAILS)


def snapshot():
    """표마다의 행 수."""
    return {
        "users": User.objects.count(),
        "courses": Course.objects.count(),
        "curriculum": CurriculumItem.objects.count(),
        "applications": Application.objects.count(),
        "notices": ContactNotice.objects.count(),
        "logs": ApplicationStatusLog.objects.count(),
    }


def test_seed_creates_courses_curriculum_staff_and_applications():
    seed()

    assert Course.objects.count() >= 3
    for course in Course.objects.all():
        assert course.curriculum_items.count() >= 3, course.slug
    assert User.objects.filter(email__in=STAFF_EMAILS, is_active=True).count() == 1
    assert len(STAFF_EMAILS) == 1
    assert 18 <= samples().count() <= 24
    assert samples().count() == SAMPLE_COUNT == Application.objects.count()


def test_seed_attaches_png_image_to_every_course(media_root):
    seed()

    for course in Course.objects.all():
        assert course.image.name.endswith(".png"), course.slug
        stored = Path(media_root) / course.image.name
        assert stored.read_bytes().startswith(b"\x89PNG"), course.slug


def test_seed_has_open_and_closed_courses_on_two_pages():
    seed()

    courses = list(Course.objects.all())
    assert any(course.is_open_on(TODAY) for course in courses)
    assert any(not course.is_open_on(TODAY) for course in courses)
    # 한 페이지(여섯 개)를 넘겨 페이지가 나뉘는 것을 볼 수 있다.
    assert len(courses) > 6
    # 모집 중인 교육의 마감일은 한 달에서 넉 달 사이다.
    for course in courses:
        if course.is_open_on(TODAY):
            assert 30 <= (course.application_deadline - TODAY).days <= 120, course.slug


def test_seed_twice_creates_no_duplicates():
    seed()
    before = snapshot()

    seed()

    assert snapshot() == before


def test_seed_keeps_edited_application_and_changed_password():
    seed()
    staff = User.objects.get(email=STAFF_EMAILS[0])
    staff.set_password("changed-by-staff")
    staff.save()
    edited = samples().filter(status="received").order_by("id").first()
    update_application(
        application_id=edited.pk,
        actor=staff,
        changes={"name": "담당자가 고친 이름", "status": "completed"},
    )
    course = Course.objects.order_by("id").first()
    Course.objects.filter(pk=course.pk).update(title="담당자가 고친 제목")
    notices_before = list(ContactNotice.objects.order_by("id").values())

    seed()

    staff.refresh_from_db()
    edited.refresh_from_db()
    course.refresh_from_db()
    assert staff.check_password("changed-by-staff")
    assert (edited.name, edited.status) == ("담당자가 고친 이름", "completed")
    assert course.title == "담당자가 고친 제목"
    assert list(ContactNotice.objects.order_by("id").values()) == notices_before


def test_seed_covers_all_application_statuses_and_notice_states():
    seed()

    rows = list(list_applications())
    assert {row.status for row in rows} == {"received", "reviewing", "completed"}
    assert {row.notice_state_value for row in rows} == {
        "scheduled",
        "sent",
        "failed",
        "missed",
    }
    tones = {
        failure_tone_of(row.notice_error_kind) for row in rows if row.notice_state_value == "failed"
    }
    assert tones == {"address", "error"}


def test_seed_shows_both_kinds_of_failure_and_missed_and_a_manual_notice():
    seed()

    # 실패: 시도했으나 실패한 것과, 발송 작업이 돌지 않아 대기인 채 날짜를 넘긴 것.
    failed = list(list_applications({"mail": "failed"}))
    assert [row for row in failed if row.contact_notices.filter(status="failed").exists()]
    assert [row for row in failed if row.contact_notices.filter(status="pending").exists()]
    # 미발송: 보낼 예약이 없다. 완료로 바꾼 신청과, 완료가 아닌데 예약이 없는 신청.
    missed = list(list_applications({"mail": "missed"}))
    assert not [row for row in missed if row.contact_notices.filter(status="pending").exists()]
    assert {row.status == "completed" for row in missed} == {True, False}
    manual = ContactNotice.objects.filter(kind="manual")
    assert manual.exists()
    assert all(notice.requested_by.email in STAFF_EMAILS for notice in manual)
    # 상세 화면에 보여 줄 상태 이력도 있다.
    assert ApplicationStatusLog.objects.exists()


def test_seed_dates_follow_run_day(run_day):
    run_day.move_to(kst(2026, 7, 1, 9, 30))

    seed()

    today = date(2026, 7, 1)
    due_today = samples().filter(contact_date=today)
    assert due_today.exists()
    assert samples().filter(contact_date__gt=today).exists()
    assert samples().filter(contact_date__lt=today).exists()
    assert Course.objects.filter(application_deadline__lt=today).exists()
    assert not Course.objects.filter(application_deadline=date(2026, 3, 10)).exists()


def test_seed_reserves_auto_notice_for_todays_applications():
    seed()

    pending_today = ContactNotice.objects.filter(
        kind="auto", status="pending", target_date=TODAY, application__contact_date=TODAY
    )
    assert pending_today.exists()
    assert not list(contact_notices_due_for_sending(now=kst(2026, 3, 10, 7, 0)).filter(kind="auto"))
    due = set(contact_notices_due_for_sending(now=kst(2026, 3, 10, 9, 0)))
    assert set(pending_today) <= due


def test_seed_sends_no_mail_and_enqueues_nothing(queued_tasks):
    seed()
    seed("--reset")

    assert mail.outbox == []
    assert queued_tasks == []


def test_seed_without_reset_leaves_stale_samples_alone(run_day):
    seed()
    before = list(samples().order_by("id").values())

    # 샘플의 날짜는 실행한 날의 14일 뒤까지다. 그보다 뒤의 날에는 "오늘"인 샘플이 없다.
    run_day.move_to(kst(2026, 3, 30, 12, 0))
    seed()

    assert list(samples().order_by("id").values()) == before
    assert not samples().filter(contact_date=date(2026, 3, 30)).exists()


def test_reset_recreates_only_sample_applications(run_day):
    seed()
    staff = User.objects.get(email=STAFF_EMAILS[0])
    staff.set_password("changed-by-staff")
    staff.save()
    real = make_application(course=Course.objects.first(), email="real.applicant@example.com")
    old_ids = set(samples().values_list("id", flat=True))
    course_rows = list(Course.objects.order_by("id").values())
    user_ids = set(User.objects.values_list("id", flat=True))

    run_day.move_to(kst(2026, 3, 15, 12, 0))
    seed("--reset")

    new_ids = set(samples().values_list("id", flat=True))
    assert new_ids and not (new_ids & old_ids)
    assert samples().count() == SAMPLE_COUNT
    assert not ContactNotice.objects.filter(application_id__in=old_ids).exists()
    assert samples().filter(contact_date=date(2026, 3, 15)).exists()
    # 샘플이 아닌 신청, 교육, 계정은 그대로다.
    real.refresh_from_db()
    assert real.email == "real.applicant@example.com"
    assert list(Course.objects.order_by("id").values()) == course_rows
    assert set(User.objects.values_list("id", flat=True)) == user_ids
    staff.refresh_from_db()
    assert staff.check_password("changed-by-staff")


def test_reset_on_empty_database_just_seeds():
    seed("--reset")
    assert samples().count() == SAMPLE_COUNT


def test_sample_emails_are_fixed_and_unique():
    assert len(set(SAMPLE_EMAILS)) == len(SAMPLE_EMAILS)
    assert all(email == email.lower() and email.endswith("@example.com") for email in SAMPLE_EMAILS)


def test_app10_seed_shows_closed_applications_and_a_reapplication_after_completion():
    seed()

    # 미처리는 완료되지 않은 채 모집 마감일이 지난 신청이다. 모집 마감일이 지난 교육의 신청에만 있다.
    closed = list(list_applications({"status": "closed"}))
    assert closed
    assert all(row.course.application_deadline < TODAY for row in closed)
    # 연락 가능 날짜가 지났어도 모집 마감일이 지나지 않은 교육의 신청은 미처리가 아니다.
    overdue = [
        row
        for row in list_applications()
        if row.contact_date < TODAY and row.status != "completed" and not row.is_closed
    ]
    assert overdue
    # 같은 사람이 완료된 뒤 같은 교육에 다시 신청한 예가 있다. 하나는 완료, 하나는 진행 중이다.
    again = [
        row
        for row in list_applications({"status": "completed"})
        if Application.objects.filter(course=row.course, email=row.email).count() == 2
    ]
    assert len(again) == 1
    pair = list_applications({"q": again[0].email, "course": again[0].course.slug})
    assert sorted(row.status for row in pair) == ["completed", "received"]
    # 진행 중인 신청은 교육과 이메일마다 하나다.
    active = [(row.course_id, row.email) for row in list_applications() if row.is_active_on(TODAY)]
    assert len(active) == len(set(active))


def test_seed_course_texts_do_not_mention_being_unpublished():
    # 공개 여부는 없다. 포털에 보이는 교육이 스스로 비공개라고 말하지 않는다.
    seed()

    for course in Course.objects.all():
        text = course.summary + course.description
        assert "공개하지 않은" not in text, course.slug
        assert "개설을 준비" not in text, course.slug
