"""지금 보낼 안내를 그 자리에서 보낸다.

    python manage.py send_contact_notices

큐와 워커를 거치지 않는다. 정기 작업과 같은 조회 함수로 대상을 얻고 같은 발송 함수로
한 건씩 보낸다. 워커와 동시에 돌아도, 여러 번 실행해도 메일은 한 통이다.
출력에는 결과별 건수만 쓴다.
"""

from collections import Counter

from django.core.management.base import BaseCommand

from applications import mailing, selectors

LABELS = {
    mailing.SENT: "보냄",
    mailing.RETRY: "재시도",
    mailing.FAILED: "실패",
    mailing.CANCELED: "취소",
    mailing.SKIPPED: "건너뜀",
    # 보냈으나 결과를 적지 못한 건. 다음 실행이 한 번 더 보낼 수 있다.
    mailing.UNRECORDED: "기록 실패",
}


class Command(BaseCommand):
    help = "지금 보낼 연락 안내 메일을 큐를 거치지 않고 보낸다."

    def handle(self, *args, **options):
        notice_ids = list(selectors.contact_notices_due_for_sending().values_list("pk", flat=True))
        counts = Counter(mailing.send_contact_notice(notice_id) for notice_id in notice_ids)
        summary = ", ".join(f"{label} {counts[result]}" for result, label in LABELS.items())
        self.stdout.write(f"안내 발송: {summary}")
