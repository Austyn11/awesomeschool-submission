"""담당 경로(scripts/ownership/)와 그 판정(scripts/check_ownership.sh)."""

from fnmatch import fnmatchcase
from itertools import combinations

import pytest

from tests.harness.conftest import REPO_ROOT, TRACKS, git, run, write

# 0단계가 갈래의 담당 경로에 만들어 둔 자리 파일
PLACEHOLDERS = {
    "portal/views.py": "a",
    "portal/urls.py": "a",
    "courses/api.py": "a",
    "courses/api_urls.py": "a",
    "courses/serializers.py": "a",
    "applications/api/public.py": "a",
    "applications/api/public_urls.py": "a",
    "applications/api/serializers_public.py": "a",
    "backoffice/views.py": "b",
    "backoffice/urls.py": "b",
    "applications/api/manage.py": "b",
    "applications/api/manage_urls.py": "b",
    "applications/api/serializers_manage.py": "b",
    "notifications/mail.py": "c",
    "applications/mailing.py": "c",
    "applications/tasks.py": "c",
    "tests/notifications/pending_tasks.txt": "c",
    "exports/services.py": "d",
    "exports/sheets.py": "d",
    "exports/csv.py": "d",
    "exports/tasks.py": "d",
    "exports/api.py": "d",
    "exports/serializers.py": "d",
    "exports/urls.py": "d",
    "templates/exports/_panel.html": "d",
    "tests/exports/pending_tasks.txt": "d",
}
# 공통 담당만 고치는 파일. 어느 갈래의 것도 아니어야 한다.
SHARED = [
    "applications/models.py",
    "applications/services.py",
    "applications/selectors.py",
    "applications/api/__init__.py",
    "exports/models.py",
    "courses/models.py",
    "accounts/models.py",
    "config/settings.py",
    "config/urls.py",
    "docs/spec.md",
    "AGENTS.md",
    "scripts/ownership/a.txt",
    "tests/conftest.py",
    "tests/factories.py",
    "pyproject.toml",
]


def patterns(track: str) -> list[str]:
    text = (REPO_ROOT / "scripts/ownership" / f"{track}.txt").read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip()]


def owners(path: str) -> list[str]:
    """그 경로를 담당하는 갈래들. check_ownership.sh의 case 패턴과 같은 뜻이다(*는 /도 맞춘다)."""
    return [
        track for track in TRACKS if any(fnmatchcase(path, pattern) for pattern in patterns(track))
    ]


def sample_path(pattern: str) -> str:
    return pattern.replace("*", "x")


def patterns_overlap(one: str, other: str) -> bool:
    return fnmatchcase(sample_path(one), other) or fnmatchcase(sample_path(other), one)


def test_ownership_patterns_do_not_overlap():
    overlaps = [
        (first, one, second, other)
        for first, second in combinations(TRACKS, 2)
        for one in patterns(first)
        for other in patterns(second)
        if patterns_overlap(one, other)
    ]
    assert overlaps == []

    tracked = git(REPO_ROOT, "ls-files").stdout.splitlines()
    shared_by_many = {path: owners(path) for path in tracked if len(owners(path)) > 1}
    assert shared_by_many == {}


def test_overlap_check_detects_shared_path():
    assert patterns_overlap("portal/*", "portal/views.py")
    assert patterns_overlap("tests/*", "tests/portal/*")
    assert not patterns_overlap("portal/*", "backoffice/*")


def test_every_placeholder_file_belongs_to_exactly_one_track():
    for path, track in PLACEHOLDERS.items():
        assert (REPO_ROOT / path).exists(), path
        assert owners(path) == [track], path


def test_shared_files_belong_to_no_track():
    for path in SHARED:
        assert owners(path) == [], path


def scope_check(repo, *arguments):
    return run(["bash", "scripts/check_ownership.sh", *arguments], cwd=repo)


def test_scope_check_rejects_shared_file(temp_repo):
    git(temp_repo, "switch", "-q", "-c", "track/a-portal")
    write(temp_repo, "applications/models.py")

    for arguments in (("a", "main"), ("auto", "main"), ("--paths", "a", "applications/models.py")):
        result = scope_check(temp_repo, *arguments)
        assert result.returncode == 1, arguments
        assert "applications/models.py" in result.stdout


def test_scope_check_rejects_committed_change_to_shared_file(temp_repo):
    git(temp_repo, "switch", "-q", "-c", "track/a-portal")
    write(temp_repo, "docs/spec.md", "# 갈래가 고친 규칙\n")
    git(temp_repo, "commit", "-q", "-am", "docs: 규칙을 고친다")

    result = scope_check(temp_repo, "a", "main")

    assert result.returncode == 1
    assert "docs/spec.md" in result.stdout


@pytest.mark.parametrize("change", ["rename", "delete"])
def test_scope_check_rejects_rename_and_delete_of_foreign_file(temp_repo, change):
    git(temp_repo, "switch", "-q", "-c", "track/a-portal")
    if change == "rename":
        (temp_repo / "portal").mkdir()
        git(temp_repo, "mv", "docs/spec.md", "portal/spec.md")
    else:
        git(temp_repo, "rm", "-q", "docs/spec.md")

    result = scope_check(temp_repo, "a", "main")

    assert result.returncode == 1
    assert "docs/spec.md" in result.stdout

    staged = scope_check(temp_repo, "--staged", "a")
    assert staged.returncode == 1


def test_scope_check_accepts_owned_paths(temp_repo):
    git(temp_repo, "switch", "-q", "-c", "track/a-portal")
    write(temp_repo, "portal/views.py")
    write(temp_repo, "tests/portal/test_x.py")
    write(temp_repo, "templates/portal/course_list.html")

    assert scope_check(temp_repo, "a", "main").returncode == 0


def test_scope_check_is_unrestricted_off_track_branches(temp_repo):
    git(temp_repo, "switch", "-q", "-c", "feat/foundation")
    write(temp_repo, "applications/models.py")

    assert scope_check(temp_repo, "auto", "main").returncode == 0


def test_scope_check_fails_for_unknown_track(temp_repo):
    assert scope_check(temp_repo, "z", "main").returncode == 2
