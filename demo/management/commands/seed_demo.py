"""샘플 데이터를 넣는다(docs/spec.md 11절).

    python manage.py seed_demo            없는 것만 만든다. 이미 있는 것은 건드리지 않는다
    python manage.py seed_demo --reset    샘플 신청만 지우고 오늘 기준으로 다시 만든다

교육과 계정을 만드는 화면이 없어서 이 명령이 유일한 등록 경로다.

- 여러 번 실행해도 교육, 계정, 신청이 중복으로 생기지 않는다.
- 담당자가 고친 신청, 바꾼 비밀번호, 고친 교육을 되돌리지 않는다.
- 날짜는 실행한 날을 기준으로 한 상대값이다. 며칠 뒤에는 "오늘이 연락 가능 날짜인
  신청"이 낡는다. 그때 --reset을 쓴다.
- 메일을 보내지 않고 큐에 넣지 않는다. 오늘이 연락 가능 날짜인 신청에는 대기 상태의
  자동 예약만 넣는다. 정기 작업이 그것을 보낸다.
- 샘플 신청은 접수 서비스를 거치지 않고 직접 만든다. 서비스는 연락 가능 날짜가 내일
  이후인 신청만 받아서 오늘이나 어제의 신청을 만들 수 없다.
- 샘플 신청은 아래의 고정된 이메일 목록으로 구분한다. 모델에 샘플 표시를 두지 않는다.
  담당자가 샘플 신청의 이메일을 고치면 그 신청은 더는 샘플로 보지 않는다.

내용은 모두 지어낸 것이다. 실제 기관의 문구와 이미지를 쓰지 않는다.
"""

from datetime import datetime, time, timedelta
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from applications.models import Application, ApplicationStatusLog, ContactNotice
from applications.services import delete_application
from courses.models import Course, CurriculumItem

IMAGES = Path(__file__).resolve().parents[2] / "images"

# 데모 계정. 정보는 README에 적는다. 비밀번호는 계정을 처음 만들 때만 넣는다.
DEMO_PASSWORD = "demo-password-2026"
STAFF = [
    ("kim.manager@example.com", "김담당"),
    ("lee.manager@example.com", "이담당"),
]
STAFF_EMAILS = [email for email, _ in STAFF]

# deadline은 실행한 날로부터의 일수다. None이면 마감이 없다.
COURSES = [
    {
        "slug": "ai-literacy-basics",
        "title": "처음 만나는 인공지능",
        "summary": "인공지능이 무엇을 하고 무엇을 못 하는지, 4주 동안 직접 써 보며 익힙니다.",
        "description": (
            "인공지능을 처음 접하는 분을 위한 입문 과정입니다. 어려운 수식 없이, 일상에서 "
            "마주치는 인공지능 서비스가 어떤 원리로 답을 내는지 살펴봅니다. 매주 짧은 실습으로 "
            "질문을 다듬는 법과 답을 검증하는 법을 연습합니다."
        ),
        "is_published": True,
        "deadline": 30,
        "curriculum": [
            (
                "인공지능은 어떻게 배우는가",
                "데이터에서 규칙을 찾는다는 것의 뜻을 예시로 살펴봅니다.",
            ),
            (
                "질문을 잘하는 법",
                "같은 질문도 맥락과 조건을 주면 답이 달라집니다. 직접 비교해 봅니다.",
            ),
            ("답을 믿어도 되는가", "그럴듯하지만 틀린 답을 가려내는 확인 습관을 익힙니다."),
            ("내 일상에 적용하기", "각자 고른 일 하나에 인공지능을 써 보고 결과를 나눕니다."),
        ],
    },
    {
        "slug": "generative-ai-at-work",
        "title": "일터에서 쓰는 생성형 AI",
        "summary": "문서 초안, 회의 정리, 자료 조사를 생성형 AI와 함께 하는 방법을 배웁니다.",
        "description": (
            "업무에 생성형 AI를 써 보고 싶은 직장인을 위한 과정입니다. 문서 작성, 요약, 자료 "
            "조사처럼 자주 하는 일을 예제로 다룹니다. 회사의 정보를 다룰 때 지켜야 할 것과 "
            "결과물을 검토하는 기준도 함께 정리합니다."
        ),
        "is_published": True,
        "deadline": None,
        "curriculum": [
            ("업무에 맞는 도구 고르기", "글, 표, 이미지마다 맞는 도구와 한계를 비교합니다."),
            ("초안을 함께 쓰기", "보고서와 메일의 초안을 만들고 고쳐 쓰는 흐름을 연습합니다."),
            ("회의와 자료 정리", "긴 글을 요약하고 할 일을 뽑아내는 방법을 다룹니다."),
            ("넣으면 안 되는 정보", "개인정보와 회사의 비밀을 다루는 원칙을 사례로 익힙니다."),
            ("검토와 책임", "결과물의 사실 확인과 출처 표기를 점검하는 목록을 만듭니다."),
        ],
    },
    {
        "slug": "digital-safety",
        "title": "디지털 안전과 개인정보",
        "summary": "계정, 비밀번호, 개인정보를 지키는 기본기를 하루 과정으로 정리합니다.",
        "description": (
            "온라인에서 나와 가족의 정보를 지키는 방법을 다루는 하루 과정입니다. 피싱 문자와 "
            "메일을 알아보는 법, 비밀번호와 2단계 인증의 설정, 서비스에 남긴 개인정보를 "
            "확인하고 지우는 방법을 실습합니다."
        ),
        "is_published": True,
        "deadline": -1,
        "curriculum": [
            ("속이는 메시지 알아보기", "피싱 문자와 메일의 공통된 특징을 실제 형태로 살펴봅니다."),
            ("계정을 지키는 설정", "비밀번호 관리와 2단계 인증을 직접 설정해 봅니다."),
            (
                "내 정보는 어디에 남아 있나",
                "가입한 서비스의 개인정보를 확인하고 지우는 법을 다룹니다.",
            ),
        ],
    },
    {
        "slug": "prompt-writing",
        "title": "질문을 잘하는 법",
        "summary": "생성형 AI에게 원하는 답을 얻는 질문을 쓰고 고치는 연습을 합니다.",
        "description": (
            "같은 도구를 써도 질문에 따라 답이 달라집니다. 목적, 맥락, 형식을 담아 질문을 쓰는 "
            "법과, 받은 답을 보고 질문을 고쳐 가는 법을 실습으로 익힙니다."
        ),
        "is_published": True,
        "deadline": 21,
        "curriculum": [
            ("좋은 질문의 세 가지", "목적, 맥락, 원하는 형식을 한 번에 담는 법을 살펴봅니다."),
            ("답을 보고 다시 묻기", "첫 답이 아쉬울 때 무엇을 고쳐 물을지 연습합니다."),
            ("내 일에 맞는 질문 모음", "자주 하는 일을 질문의 틀로 정리해 둡니다."),
        ],
    },
    {
        "slug": "ai-ethics",
        "title": "인공지능과 윤리",
        "summary": "편향, 저작권, 책임의 문제를 사례로 살펴보고 함께 토론합니다.",
        "description": (
            "인공지능이 내놓은 답을 누가 책임지는지, 학습에 쓰인 자료의 권리는 누구에게 있는지를 "
            "사례 중심으로 다룹니다. 정답을 주기보다 판단의 기준을 세우는 과정입니다."
        ),
        "is_published": True,
        "deadline": None,
        "curriculum": [
            ("편향은 어디서 오는가", "학습한 자료가 답에 남기는 흔적을 예제로 봅니다."),
            ("만든 것의 주인", "생성한 글과 그림의 저작권을 둘러싼 논의를 정리합니다."),
            ("책임의 자리", "잘못된 답으로 생긴 일의 책임을 사례로 토론합니다."),
        ],
    },
    {
        "slug": "media-literacy",
        "title": "가짜 정보 가려내기",
        "summary": "출처를 확인하고 조작된 글과 이미지를 알아보는 방법을 익힙니다.",
        "description": (
            "온라인에서 만나는 정보의 출처를 확인하는 절차를 배웁니다. 조작된 이미지와 영상의 "
            "특징, 믿을 만한 자료를 찾는 법을 직접 해 보며 익힙니다."
        ),
        "is_published": True,
        "deadline": 14,
        "curriculum": [
            ("출처를 거슬러 올라가기", "처음 올린 곳과 날짜를 찾는 절차를 따라 해 봅니다."),
            ("조작된 이미지의 흔적", "합성하거나 생성한 이미지에서 자주 보이는 특징을 살펴봅니다."),
            ("확인하고 공유하기", "공유하기 전에 거칠 확인의 목록을 만듭니다."),
        ],
    },
    {
        "slug": "coding-first-steps",
        "title": "코딩 첫걸음",
        "summary": "프로그래밍을 처음 해 보는 분이 작은 프로그램을 끝까지 만들어 봅니다.",
        "description": (
            "설치 없이 브라우저에서 시작합니다. 변수, 조건, 반복을 익히고 마지막 주에는 각자 "
            "고른 작은 프로그램을 완성합니다. 인공지능 도구에게 도움을 받는 법도 함께 다룹니다."
        ),
        "is_published": True,
        "deadline": 45,
        "curriculum": [
            ("순서대로 시키기", "컴퓨터에게 일을 시키는 가장 작은 단위를 써 봅니다."),
            ("조건과 반복", "상황에 따라 다르게, 여러 번 하게 만드는 법을 익힙니다."),
            ("작은 프로그램 완성하기", "각자 고른 주제로 끝까지 만들어 봅니다."),
        ],
    },
    {
        "slug": "data-thinking",
        "title": "데이터로 생각하기",
        "summary": "표와 그래프를 읽고 숫자로 판단하는 연습을 합니다. 개설을 준비하고 있습니다.",
        "description": (
            "뉴스와 보고서의 숫자를 비판적으로 읽는 과정입니다. 평균과 비율의 함정, 그래프가 "
            "주는 인상, 표본의 크기를 예제로 다룹니다. 아직 공개하지 않은 과정입니다."
        ),
        "is_published": False,
        "deadline": None,
        "curriculum": [
            ("숫자를 의심하는 법", "평균과 비율이 감추는 것을 예제로 살펴봅니다."),
            ("그래프 읽기", "축과 눈금이 인상을 어떻게 바꾸는지 비교합니다."),
            ("작은 표본의 함정", "몇 사람의 결과로 전체를 말할 수 있는지 따져 봅니다."),
        ],
    },
]

AI, WORK, SAFETY = "ai-literacy-basics", "generative-ai-at-work", "digital-safety"

# 샘플 신청. 날짜는 모두 실행한 날로부터의 일수다.
# (이메일, 이름, 주소, 교육, 연락 가능 날짜, 상태, 안내 기록들, 며칠 전에 접수했는지)
# 안내 기록은 (구분, 상태, 기준 날짜, 오류 종류)다.
# 주석은 목록의 "안내" 칸에 보일 값이다. 여섯 값이 모두 있다.
SAMPLES = [
    # 예정
    (
        "sample01@example.com",
        "강하늘",
        "서울시 마포구 샘플로 1",
        AI,
        3,
        "received",
        [("auto", "pending", 3, "")],
        1,
    ),
    (
        "sample02@example.com",
        "고은비",
        "서울시 성동구 샘플로 2",
        AI,
        5,
        "received",
        [("auto", "pending", 5, "")],
        1,
    ),
    (
        "sample03@example.com",
        "권도윤",
        "경기도 성남시 샘플로 3",
        AI,
        7,
        "reviewing",
        [("auto", "pending", 7, "")],
        2,
    ),
    (
        "sample04@example.com",
        "남서연",
        "인천시 연수구 샘플로 4",
        WORK,
        2,
        "received",
        [("auto", "pending", 2, "")],
        2,
    ),
    (
        "sample05@example.com",
        "노지호",
        "대전시 유성구 샘플로 5",
        WORK,
        10,
        "reviewing",
        [("auto", "pending", 10, "")],
        3,
    ),
    (
        "sample06@example.com",
        "문가은",
        "부산시 해운대구 샘플로 6",
        WORK,
        14,
        "received",
        [("auto", "pending", 14, "")],
        0,
    ),
    (
        "sample07@example.com",
        "민시우",
        "광주시 북구 샘플로 7",
        AI,
        1,
        "received",
        [("auto", "pending", 1, "")],
        0,
    ),
    # 오늘 발송 예정. 정기 작업이 08시 이후에 실제로 보낸다.
    (
        "sample08@example.com",
        "박나래",
        "서울시 은평구 샘플로 8",
        AI,
        0,
        "received",
        [("auto", "pending", 0, "")],
        4,
    ),
    (
        "sample09@example.com",
        "배준서",
        "경기도 수원시 샘플로 9",
        WORK,
        0,
        "reviewing",
        [("auto", "pending", 0, "")],
        5,
    ),
    # 발송 완료
    (
        "sample10@example.com",
        "서다인",
        "서울시 강서구 샘플로 10",
        WORK,
        -3,
        "reviewing",
        [("auto", "sent", -3, "")],
        9,
    ),
    (
        "sample11@example.com",
        "손민재",
        "대구시 수성구 샘플로 11",
        SAFETY,
        -6,
        "completed",
        [("auto", "sent", -6, "")],
        12,
    ),
    (
        "sample12@example.com",
        "신유나",
        "울산시 남구 샘플로 12",
        AI,
        -2,
        "received",
        [("auto", "sent", -2, "")],
        8,
    ),
    # 실패: 받는 주소가 거부됨("주소 확인")
    (
        "sample13@example.com",
        "안태윤",
        "세종시 샘플로 13",
        WORK,
        -1,
        "received",
        [("auto", "failed", -1, "SMTPRecipientsRefused")],
        6,
    ),
    # 실패: 메일 서버 쪽의 문제("발송 오류")
    (
        "sample14@example.com",
        "오수아",
        "강원도 춘천시 샘플로 14",
        SAFETY,
        -2,
        "reviewing",
        [("auto", "failed", -2, "SMTPServerDisconnected")],
        9,
    ),
    # 빈칸: 완료된 신청
    (
        "sample15@example.com",
        "유건우",
        "충청북도 청주시 샘플로 15",
        SAFETY,
        -5,
        "completed",
        [("auto", "canceled", -5, "")],
        11,
    ),
    (
        "sample16@example.com",
        "윤채원",
        "전라북도 전주시 샘플로 16",
        WORK,
        4,
        "completed",
        [("auto", "canceled", 4, "")],
        7,
    ),
    # 미발송: 대기 기록이 날짜를 넘김
    (
        "sample17@example.com",
        "이로운",
        "경상남도 창원시 샘플로 17",
        AI,
        -1,
        "received",
        [("auto", "pending", -1, "")],
        6,
    ),
    # 미발송: 당일에 완료에서 되돌려 예약이 없음
    (
        "sample18@example.com",
        "임소율",
        "제주도 제주시 샘플로 18",
        WORK,
        0,
        "received",
        [("auto", "canceled", 0, "")],
        5,
    ),
    # 발송 완료: 자동이 실패한 뒤 담당자가 직접 보냄
    (
        "sample19@example.com",
        "장하준",
        "서울시 노원구 샘플로 19",
        SAFETY,
        -4,
        "reviewing",
        [("auto", "failed", -4, "TimeoutError"), ("manual", "sent", -4, "")],
        10,
    ),
    # 오늘 발송 예정: 담당자가 방금 직접 보내기를 누름
    (
        "sample20@example.com",
        "정아린",
        "경기도 고양시 샘플로 20",
        AI,
        -1,
        "reviewing",
        [("auto", "canceled", -1, ""), ("manual", "pending", -1, "")],
        6,
    ),
    # 다시 신청: 위의 sample17(종료된 신청)과 같은 사람이 같은 교육에 다시 신청했다.
    # 진행 중인 신청은 교육과 이메일마다 하나이고, 끝난 신청 뒤에는 다시 신청할 수 있다.
    (
        "sample17@example.com",
        "이로운",
        "경상남도 창원시 샘플로 17",
        AI,
        6,
        "received",
        [("auto", "pending", 6, "")],
        0,
    ),
]
SAMPLE_COUNT = len(SAMPLES)
# 다시 신청한 예가 있어 같은 이메일이 두 번 나온다. 한 번씩만 적는다.
SAMPLE_EMAILS = list(dict.fromkeys(sample[0] for sample in SAMPLES))

# 상태마다 거쳐 온 이력. 상세 화면의 이력 칸에 보인다.
STATUS_HISTORY = {
    "received": [],
    "reviewing": [("received", "reviewing")],
    "completed": [("received", "reviewing"), ("reviewing", "completed")],
}
# 당일에 완료에서 되돌린 신청의 이력
REOPENED_HISTORY = [("received", "completed"), ("completed", "received")]
REOPENED_EMAIL = "sample18@example.com"


class Command(BaseCommand):
    help = "샘플 교육, 담당자 계정, 신청을 넣는다. 이미 있는 것은 건드리지 않는다."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="샘플 신청과 그 기록만 지우고 오늘 기준으로 다시 만든다. "
            "교육, 계정, 샘플이 아닌 신청은 건드리지 않는다.",
        )

    @transaction.atomic
    def handle(self, *args, reset: bool = False, **options):
        today = timezone.localdate()

        staff, new_staff = self._seed_staff()
        courses, new_courses = self._seed_courses(today)

        removed = self._remove_samples(staff[0]) if reset else 0
        new_samples = self._seed_samples(today, courses, staff[0])

        # 개수만 알린다. 이름이나 이메일을 출력하지 않는다.
        self.stdout.write(
            f"샘플 데이터: 계정 {new_staff}개, 교육 {new_courses}개, 신청 {new_samples}건을 만들었습니다."
            + (f" 샘플 신청 {removed}건을 지우고 다시 만들었습니다." if reset else "")
        )

    def _seed_staff(self) -> tuple[list[User], int]:
        created = 0
        staff = []
        for email, name in STAFF:
            user = User.objects.filter(email=email).first()
            if user is None:
                user = User.objects.create_user(email, DEMO_PASSWORD, name=name)
                created += 1
            staff.append(user)
        return staff, created

    def _seed_courses(self, today) -> tuple[dict[str, Course], int]:
        created = 0
        courses = {}
        for spec in COURSES:
            course = Course.objects.filter(slug=spec["slug"]).first()
            if course is None:
                course = self._create_course(spec, today)
                created += 1
            courses[spec["slug"]] = course
        return courses, created

    def _create_course(self, spec: dict, today) -> Course:
        deadline = spec["deadline"]
        course = Course(
            slug=spec["slug"],
            title=spec["title"],
            summary=spec["summary"],
            description=spec["description"],
            is_published=spec["is_published"],
            application_deadline=None if deadline is None else today + timedelta(days=deadline),
        )
        with (IMAGES / f"{spec['slug']}.png").open("rb") as image:
            course.image.save(f"{spec['slug']}.png", File(image), save=False)
        course.save()
        CurriculumItem.objects.bulk_create(
            CurriculumItem(course=course, order=order, title=title, description=description)
            for order, (title, description) in enumerate(spec["curriculum"], start=1)
        )
        return course

    def _remove_samples(self, actor: User) -> int:
        # 신청의 삭제는 서비스 함수 하나만 한다. 이력과 안내 기록이 함께 지워진다.
        ids = list(Application.objects.filter(email__in=SAMPLE_EMAILS).values_list("id", flat=True))
        for application_id in ids:
            delete_application(application_id=application_id, actor=actor)
        return len(ids)

    def _seed_samples(self, today, courses: dict[str, Course], actor: User) -> int:
        now = timezone.now()
        existing = set(
            Application.objects.filter(email__in=SAMPLE_EMAILS).values_list("email", flat=True)
        )
        created = 0
        for email, name, address, slug, offset, status, notices, days_ago in SAMPLES:
            if email in existing:
                continue
            received_at = now - timedelta(days=days_ago, hours=created % 7)
            application = Application.objects.create(
                course=courses[slug],
                name=name,
                email=email,
                address=address,
                contact_date=today + timedelta(days=offset),
                status=status,
                consented_at=received_at,
            )
            # 접수 시각은 저장할 때 지금으로 채워진다. 목록의 정렬이 보이도록 흩어 놓는다.
            Application.objects.filter(pk=application.pk).update(created_at=received_at)

            history = REOPENED_HISTORY if email == REOPENED_EMAIL else STATUS_HISTORY[status]
            for from_status, to_status in history:
                ApplicationStatusLog.objects.create(
                    application=application,
                    from_status=from_status,
                    to_status=to_status,
                    changed_by=actor,
                )
            for kind, notice_status, notice_offset, error_kind in notices:
                self._create_notice(
                    application,
                    kind,
                    notice_status,
                    today + timedelta(days=notice_offset),
                    error_kind,
                    actor,
                )
            created += 1
        return created

    def _create_notice(self, application, kind, status, target_date, error_kind, actor) -> None:
        manual = kind == ContactNotice.Kind.MANUAL
        # 보냈거나 실패한 기록에는 시도한 흔적을 남긴다. 자동은 그날 08시부터 시도한다.
        attempted_at = timezone.make_aware(datetime.combine(target_date, time(8, 20)))
        attempted_at = min(attempted_at, timezone.now())
        fields = {}
        if status == ContactNotice.Status.SENT:
            fields = {"attempts": 1, "last_attempted_at": attempted_at, "sent_at": attempted_at}
        elif status == ContactNotice.Status.FAILED:
            fields = {
                "attempts": 1 if manual else 3,
                "last_attempted_at": attempted_at,
                "error_kind": error_kind,
            }
        ContactNotice.objects.create(
            application=application,
            target_date=target_date,
            kind=kind,
            status=status,
            requested_by=actor if manual else None,
            **fields,
        )
