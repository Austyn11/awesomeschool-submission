"""서비스와 조회 함수는 DB에 적기만 한다. 큐와 메일 도구를 건드리지 않는다.

정적 검사는 보조 수단이다. 실제로 큐와 메일에 닿지 않는다는 것은 tests/applications의
MAIL-02, MAIL-07 테스트가 실행 결과로 확인한다.
"""

import ast

from tests.harness.conftest import REPO_ROOT

FORBIDDEN = (
    "celery",
    "kombu",
    "redis",
    "smtplib",
    "django.core.mail",
    "notifications",
    "applications.tasks",
    "applications.mailing",
)
FILES = ("applications/services.py", "applications/selectors.py")


def imported_modules(source: str, package: str) -> set[str]:
    modules = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = ".".join(part for part in (package, base) if part)
            modules.add(base)
            modules |= {f"{base}.{alias.name}" for alias in node.names}
    return modules


def forbidden_imports(source: str, package: str = "applications") -> list[str]:
    return sorted(
        module
        for module in imported_modules(source, package)
        if any(module == name or module.startswith(name + ".") for name in FORBIDDEN)
    )


def test_services_and_selectors_import_no_queue_or_mail():
    for relative in FILES:
        source = (REPO_ROOT / relative).read_text(encoding="utf-8")
        assert forbidden_imports(source) == [], relative


def test_purity_check_detects_forbidden_import():
    assert forbidden_imports("from django.core.mail import send_mail\n") == [
        "django.core.mail",
        "django.core.mail.send_mail",
    ]
    assert forbidden_imports("from . import tasks\n") == ["applications.tasks"]
    assert forbidden_imports("from .mailing import send\n") == [
        "applications.mailing",
        "applications.mailing.send",
    ]
    assert forbidden_imports("import celery\n") == ["celery"]
    assert forbidden_imports("from django.db import transaction\n") == []
