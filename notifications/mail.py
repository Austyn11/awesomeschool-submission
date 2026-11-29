"""메일 한 통을 보내는 함수. 신청을 모른다.

받는 주소, 제목, 본문을 인자로 받는다. 누구에게 무엇을 보낼지는 부르는 쪽이 정한다.
"""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection


def send_mail(*, to: str, subject: str, text_body: str, html_body: str | None = None) -> None:
    """메일 한 통을 보낸다. 실패하면 예외를 그대로 올린다. 잡는 것은 부르는 쪽이다.

    메일 서버 호출에 타임아웃을 건다. 부르는 쪽이 DB의 잠금을 쥔 채로 기다리기 때문이다.
    """
    connection = get_connection(timeout=settings.EMAIL_TIMEOUT)
    message = EmailMultiAlternatives(
        subject=subject, body=text_body, to=[to], connection=connection
    )
    if html_body is not None:
        message.attach_alternative(html_body, "text/html")
    message.send()
