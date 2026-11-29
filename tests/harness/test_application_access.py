"""신청은 서비스와 조회 함수를 거쳐서만 읽고 쓴다(AGENTS.md "핵심 원칙").

이 검사가 보지 못하는 것: 관계를 거친 접근(course.applications), 문자열로 만든 이름.
그런 것은 검토에서 본다.
"""

import ast

from tests.harness.conftest import REPO_ROOT, app_python_files

MANAGERS = {"objects", "_default_manager", "_base_manager"}
# 예외: 모델 정의, 서비스, 조회 함수, 샘플 데이터
ALLOWED = {
    "applications/models.py",
    "applications/services.py",
    "applications/selectors.py",
}
ALLOWED_PREFIXES = ("demo/",)


def direct_access_lines(source: str) -> list[int]:
    """Application.objects처럼 신청의 매니저를 직접 쓰는 줄."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Attribute) and node.attr in MANAGERS):
            continue
        owner = node.value
        name = owner.id if isinstance(owner, ast.Name) else getattr(owner, "attr", None)
        if name == "Application":
            lines.append(node.lineno)
    return sorted(lines)


def delete_calls(source: str) -> list[tuple[str, int, str]]:
    """.delete() 호출마다 (감싼 함수의 이름, 줄 번호, 호출 대상의 코드)."""
    found = []

    def visit(node, function):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = node.name
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "delete"
        ):
            found.append((function, node.lineno, ast.unparse(node.func.value)))
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(source), "")
    return found


def checked_files():
    for path in app_python_files():
        relative = path.relative_to(REPO_ROOT).as_posix()
        if relative in ALLOWED or relative.startswith(ALLOWED_PREFIXES):
            continue
        yield relative, path.read_text(encoding="utf-8")


def test_application_objects_is_used_only_in_services_and_selectors():
    violations = {
        relative: lines
        for relative, source in checked_files()
        if (lines := direct_access_lines(source))
    }
    assert violations == {}


def test_application_is_deleted_only_in_delete_application():
    services = (REPO_ROOT / "applications/services.py").read_text(encoding="utf-8")
    assert [function for function, _, _ in delete_calls(services)] == ["delete_application"]

    elsewhere = {
        relative: calls
        for relative, source in checked_files()
        if (calls := [call for call in delete_calls(source) if "application" in call[2].lower()])
    }
    assert elsewhere == {}


def test_access_check_detects_direct_query():
    source = (
        "from applications.models import Application\n"
        "from applications import models\n"
        "\n"
        "rows = Application.objects.filter(status='received')\n"
        "one = models.Application._default_manager.get(pk=1)\n"
        "fine = Course.objects.all()\n"
    )
    assert direct_access_lines(source) == [4, 5]


def test_delete_check_detects_delete_outside_service():
    source = "def view(request, application):\n    application.delete()\n"
    assert delete_calls(source) == [("view", 2, "application")]
