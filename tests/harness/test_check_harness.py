"""문서와 테스트의 연결 검사(scripts/check_harness.py)."""

import sys

from tests.harness.conftest import REPO_ROOT, run, write


def harness_check(root):
    return run([sys.executable, REPO_ROOT / "scripts/check_harness.py", "--root", root], cwd=root)


def test_harness_check_passes_on_this_repository():
    result = harness_check(REPO_ROOT)
    assert result.returncode == 0, result.stdout


def test_harness_check_passes_on_clean_copy(temp_repo):
    assert harness_check(temp_repo).returncode == 0


def test_harness_check_rejects_test_with_unknown_rule(temp_repo):
    # 줄의 처음에 def를 두지 않는다. 이 파일 자신이 검사에 걸리지 않게 한다.
    name = "test_" + "app99_something"
    write(temp_repo, "tests/portal/test_form.py", f"def {name}():\n    pass\n")

    result = harness_check(temp_repo)

    assert result.returncode == 1
    assert "APP-99" in result.stdout


def test_harness_check_accepts_test_with_known_rule(temp_repo):
    name = "test_" + "app01_something"
    write(temp_repo, "tests/portal/test_form.py", f"def {name}():\n    pass\n")

    assert harness_check(temp_repo).returncode == 0


def test_harness_check_rejects_table_pointing_to_missing_file(temp_repo):
    path = temp_repo / "docs/verification.md"
    lines = path.read_text(encoding="utf-8").splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith("| COURSE-01 |"))
    cells = lines[index].split("|")
    cells[3] = " test_nope "
    lines[index] = "|".join(cells)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = harness_check(temp_repo)

    assert result.returncode == 1
    assert "test_nope" in result.stdout


def test_harness_check_rejects_duplicate_rule(temp_repo):
    path = temp_repo / "docs/verification.md"
    text = path.read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| COURSE-01 |"))
    path.write_text(text.replace(row, row + "\n" + row), encoding="utf-8")

    result = harness_check(temp_repo)

    assert result.returncode == 1
    assert "COURSE-01" in result.stdout
