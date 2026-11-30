"""편집 전 훅, 명령 실행 전 훅, 커밋 전 훅(docs/verification.md "하네스 검사가 잡는 것")."""

import json
import sys

import pytest

from tests.harness.conftest import git, make_repo, run, write

# main에 직접 커밋하게 하는 환경변수. 이름을 그대로 적은 명령은 명령 실행 전 훅이 막으므로
# 둘로 나눠 이어 붙인다.
MAIN_OVERRIDE = "ALLOW_MAIN" + "_COMMIT=1"


def edit_hook(repo, relative):
    payload = json.dumps({"tool_input": {"file_path": str(repo / relative)}})
    return run([sys.executable, "scripts/hooks/check_edit_scope.py"], cwd=repo, stdin=payload)


def command_hook(repo, command):
    payload = json.dumps({"tool_input": {"command": command}})
    return run([sys.executable, "scripts/hooks/check_git_command.py"], cwd=repo, stdin=payload)


def pre_commit(repo):
    return run(["bash", ".githooks/pre-commit"], cwd=repo)


def test_edit_hook_blocks_file_outside_track(temp_repo):
    git(temp_repo, "switch", "-q", "-c", "track/a-portal")

    for relative in ("applications/models.py", "docs/spec.md", "backoffice/views.py"):
        result = edit_hook(temp_repo, relative)
        assert result.returncode == 2, relative
        assert relative in result.stderr


def test_edit_hook_allows_owned_file_and_non_track_branch(temp_repo):
    git(temp_repo, "switch", "-q", "-c", "track/a-portal")
    assert edit_hook(temp_repo, "portal/views.py").returncode == 0
    assert edit_hook(temp_repo, "tests/portal/test_form.py").returncode == 0

    git(temp_repo, "switch", "-q", "-c", "feat/foundation")
    assert edit_hook(temp_repo, "applications/models.py").returncode == 0


@pytest.mark.parametrize(
    "command",
    [
        "git commit --no-verify -m x",
        "git commit -n -m x",
        "git add -A && git commit -m x --no-verify",
        "git -C /somewhere commit -n -m x",
        "git push --force",
        "git push -f origin main",
        "git push --force-with-lease",
        f"{MAIN_OVERRIDE} git commit -m x",
    ],
)
def test_command_hook_blocks_no_verify_force_push_and_main_override(temp_repo, command):
    result = command_hook(temp_repo, command)
    assert result.returncode == 2
    assert result.stderr


@pytest.mark.parametrize(
    "command",
    [
        'git commit -m "fix: -n 옵션 설명"',
        'git commit -m "docs: --no-verify를 쓰지 않는다"',
        "git push origin feat/foundation",
        "git push -u origin feat/foundation",
        "git status",
        "make check",
    ],
)
def test_command_hook_allows_flag_like_text_in_message(temp_repo, command):
    assert command_hook(temp_repo, command).returncode == 0


def test_pre_commit_blocks_commit_on_main(temp_repo):
    write(temp_repo, "notes.txt")
    git(temp_repo, "add", "notes.txt")

    result = pre_commit(temp_repo)

    assert result.returncode != 0
    assert "main" in result.stderr


def test_pre_commit_allows_first_commit_on_main(tmp_path):
    repo = make_repo(tmp_path / "fresh", first_commit=False)
    git(repo, "add", "-A")

    assert pre_commit(repo).returncode == 0


def test_pre_commit_allows_ordinary_commit_on_work_branch(temp_repo):
    git(temp_repo, "switch", "-q", "-c", "feat/foundation")
    write(temp_repo, "notes.txt")
    git(temp_repo, "add", "notes.txt")

    assert pre_commit(temp_repo).returncode == 0


def test_pre_commit_blocks_env_file_and_private_key(temp_repo):
    git(temp_repo, "switch", "-q", "-c", "feat/foundation")

    write(temp_repo, ".env", "SECRET=1\n")
    git(temp_repo, "add", "-f", ".env")
    assert pre_commit(temp_repo).returncode != 0
    git(temp_repo, "rm", "-q", "--cached", ".env")

    write(temp_repo, "key.sa.json", "{}\n")
    git(temp_repo, "add", "-f", "key.sa.json")
    assert pre_commit(temp_repo).returncode != 0
    git(temp_repo, "rm", "-q", "--cached", "key.sa.json")

    # 머리글을 그대로 적으면 이 저장소의 커밋 전 훅에 걸린다. 둘로 나눠 이어 붙인다.
    header = "-----BEGIN " + "PRIVATE KEY-----"
    write(temp_repo, "notes.txt", header + "\n")
    git(temp_repo, "add", "notes.txt")
    assert pre_commit(temp_repo).returncode != 0


def test_pre_commit_blocks_file_outside_track(temp_repo):
    git(temp_repo, "switch", "-q", "-c", "track/a-portal")
    write(temp_repo, "docs/spec.md", "# 갈래가 고친 규칙\n")
    git(temp_repo, "add", "docs/spec.md")
    assert pre_commit(temp_repo).returncode != 0

    git(temp_repo, "restore", "--staged", "docs/spec.md")
    write(temp_repo, "portal/views.py")
    git(temp_repo, "add", "portal/views.py")
    assert pre_commit(temp_repo).returncode == 0


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 7 --merge",
        "cd /tmp && gh pr merge 7 --merge 2>&1 | tail -1",
        "for i in 1 2; do sleep 1; done; gh pr merge 12 --merge",
        "gh -R owner/name pr merge 3 --squash",
    ],
)
def test_command_hook_blocks_direct_pr_merge(temp_repo, command):
    # 합치기는 CI와 최신 여부를 확인하는 make merge로만 한다.
    result = command_hook(temp_repo, command)
    assert result.returncode == 2
    assert "make merge" in result.stderr


@pytest.mark.parametrize(
    "command",
    ["gh pr view 7", "gh pr checks 7", "make merge PR=7", "git commit -m 'gh pr merge를 막는다'"],
)
def test_command_hook_allows_other_pr_commands(temp_repo, command):
    assert command_hook(temp_repo, command).returncode == 0
