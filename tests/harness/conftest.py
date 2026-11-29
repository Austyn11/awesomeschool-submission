"""구조와 하네스의 검사를 확인하는 테스트의 도구.

검사마다 "지금의 저장소가 통과한다"와 "위반을 넣으면 걸린다"를 짝으로 확인한다.
"""

import configparser
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_NAMES = (
    "common",
    "accounts",
    "courses",
    "notifications",
    "applications",
    "exports",
    "portal",
    "backoffice",
    "demo",
)
TRACKS = ("a", "b", "c", "d", "e", "f")

# 실제 저장소와 사용자의 git 설정, 훅에 기대지 않는다.
GIT_ENV = {
    **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    "GIT_AUTHOR_NAME": "tester",
    "GIT_AUTHOR_EMAIL": "tester@example.com",
    "GIT_COMMITTER_NAME": "tester",
    "GIT_COMMITTER_EMAIL": "tester@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def read_layers() -> list[set[str]]:
    """.importlinter의 층을 위에서부터 읽는다. 층의 순서는 그 파일 하나에만 있다."""
    parser = configparser.ConfigParser()
    parser.read(REPO_ROOT / ".importlinter", encoding="utf-8")
    lines = parser["importlinter:contract:layers"]["layers"].strip().splitlines()
    return [{name.strip() for name in line.split("|")} for line in lines if line.strip()]


def app_python_files() -> list[Path]:
    """앱 아홉 개의 파이썬 파일. 마이그레이션은 뺀다."""
    files = []
    for app in APP_NAMES:
        for path in sorted((REPO_ROOT / app).rglob("*.py")):
            if "migrations" not in path.parts:
                files.append(path)
    return files


def run(command, cwd, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(part) for part in command],
        cwd=cwd,
        env=GIT_ENV,
        input=stdin,
        capture_output=True,
        text=True,
    )


def git(repo: Path, *arguments: str) -> subprocess.CompletedProcess:
    result = run(["git", *arguments], cwd=repo)
    assert result.returncode == 0, result.stderr
    return result


def write(repo: Path, relative: str, content: str = "x\n") -> Path:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def make_repo(path: Path, first_commit: bool = True) -> Path:
    """검사 스크립트와 훅을 복사한 임시 git 저장소."""
    path.mkdir(parents=True, exist_ok=True)
    shutil.copytree(REPO_ROOT / "scripts", path / "scripts")
    shutil.copytree(REPO_ROOT / ".githooks", path / ".githooks")
    write(path, "docs/verification.md", (REPO_ROOT / "docs/verification.md").read_text("utf-8"))
    write(path, "docs/spec.md", "# spec\n")
    write(path, "tests/__init__.py", "")
    git(path, "init", "-q", "-b", "main")
    if first_commit:
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", "chore: 첫 커밋")
    return path


@pytest.fixture
def temp_repo(tmp_path) -> Path:
    return make_repo(tmp_path / "repo")
