"""공용 픽스처. 갈래의 도구는 자기 테스트 폴더의 conftest.py에 둔다."""

import threading

import pytest
from django.db import connections


@pytest.fixture(autouse=True)
def queued_tasks(monkeypatch):
    """큐 등록을 가로챈다. (작업 이름, args, kwargs)를 모으고 Redis에 닿지 않는다."""
    calls = []

    def record(self, args=None, kwargs=None, **options):
        calls.append((self.name, tuple(args or ()), dict(kwargs or {})))

    monkeypatch.setattr("celery.app.task.Task.apply_async", record)
    return calls


@pytest.fixture
def run_concurrently():
    """함수들을 스레드마다 하나씩 동시에 시작하고 결과나 예외를 순서대로 돌려준다.

    스레드는 서로 다른 DB 연결을 쓴다. django_db(transaction=True)인 테스트에서 쓴다.
    """

    def run(*functions):
        barrier = threading.Barrier(len(functions))
        results = [None] * len(functions)

        def worker(index, function):
            try:
                barrier.wait(timeout=10)
                results[index] = function()
            except Exception as exc:  # noqa: BLE001 - 예외도 결과다
                results[index] = exc
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=worker, args=(index, function))
            for index, function in enumerate(functions)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        return results

    return run


@pytest.fixture
def staff(db):
    """활성 담당자."""
    from tests.factories import make_user

    return make_user(email="staff@example.com")


@pytest.fixture
def staff_client(client, staff):
    """담당자로 로그인한 테스트 클라이언트."""
    client.force_login(staff)
    return client
