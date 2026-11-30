"""메일 갈래의 테스트 도구."""

import smtplib
import threading
from datetime import date
from types import SimpleNamespace

import pytest
import time_machine

from tests.factories import kst

TODAY = date(2026, 3, 10)
# 발송 시각(08시)이 지난 오전이다.
NOW = kst(2026, 3, 10, 9, 0)

LOCMEM_SEND = "django.core.mail.backends.locmem.EmailBackend.send_messages"


@pytest.fixture(autouse=True)
def frozen_now():
    """지금은 2026-03-10 09:00(한국 시간)이다. 다른 시각이 필요하면 traveller.move_to를 쓴다."""
    with time_machine.travel(NOW, tick=False) as traveller:
        yield traveller


@pytest.fixture
def failing_mail(monkeypatch):
    """메일 전송을 실패시킨다. 던질 예외를 바꾸려면 돌려받은 목록의 첫 값을 바꾼다.

    기본 예외는 받는 주소의 거부이고, 문구에 받는 주소가 들어 있다.
    """
    raised = [smtplib.SMTPRecipientsRefused({"secret@example.com": (550, b"User unknown")})]

    def fail(self, messages):
        raise raised[0]

    monkeypatch.setattr(LOCMEM_SEND, fail)
    return raised


@pytest.fixture
def gated_mail(monkeypatch):
    """전송을 도중에 세운다. 동시 실행의 테스트가 "보내는 중"인 순간을 만드는 데 쓴다.

    entered가 켜지면 한 실행이 전송 안에 있다(기록의 잠금을 쥔 채다). release를 켜면
    전송이 끝난다. release를 켜지 않아도 5초 뒤에는 풀려 테스트가 멈추지 않는다.
    """
    from django.core.mail.backends import locmem

    gate = SimpleNamespace(entered=threading.Event(), release=threading.Event())
    original = locmem.EmailBackend.send_messages

    def send(self, messages):
        gate.entered.set()
        gate.release.wait(timeout=5)
        return original(self, messages)

    monkeypatch.setattr(LOCMEM_SEND, send)
    return gate
