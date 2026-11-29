import smtplib

import pytest
from django.core import mail as django_mail

from notifications.mail import send_mail


def test_send_mail_delivers_one_message_with_both_bodies(settings):
    send_mail(
        to="someone@example.com",
        subject="[교육] 교육 안내",
        text_body="글자 본문",
        html_body="<p>HTML 본문</p>",
    )

    assert len(django_mail.outbox) == 1
    message = django_mail.outbox[0]
    assert message.to == ["someone@example.com"]
    assert message.subject == "[교육] 교육 안내"
    assert message.from_email == settings.DEFAULT_FROM_EMAIL
    assert message.body == "글자 본문"
    assert message.alternatives == [("<p>HTML 본문</p>", "text/html")]


def test_send_mail_without_html_sends_text_only():
    send_mail(to="someone@example.com", subject="제목", text_body="글자 본문")

    assert django_mail.outbox[0].alternatives == []


def test_send_mail_uses_configured_timeout(settings, monkeypatch):
    settings.EMAIL_TIMEOUT = 7
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    connections = []

    def send_messages(self, messages):
        connections.append(self)
        return len(messages)

    # 실제 SMTP 백엔드를 쓰되 서버에는 닿지 않는다. 연결에 실린 타임아웃만 본다.
    monkeypatch.setattr("django.core.mail.backends.smtp.EmailBackend.send_messages", send_messages)

    send_mail(to="someone@example.com", subject="제목", text_body="본문")

    assert [connection.timeout for connection in connections] == [7]


def test_send_mail_raises_on_failure(failing_mail):
    with pytest.raises(smtplib.SMTPRecipientsRefused):
        send_mail(to="someone@example.com", subject="제목", text_body="본문")

    assert django_mail.outbox == []
