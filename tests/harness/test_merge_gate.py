"""합치기 전의 확인(scripts/merge_pr.py). 풀 리퀘스트의 CI가 실패했거나 끝나지 않았으면,
또는 브랜치가 지금의 main을 담고 있지 않으면 합치지 않는다."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "merge_pr.py"
spec = importlib.util.spec_from_file_location("merge_pr", SCRIPT)
merge_pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge_pr)


def pull_request(**changes):
    data = {
        "state": "OPEN",
        "baseRefName": "main",
        "headRefOid": "a" * 40,
        "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "SUCCESS"}],
    }
    data.update(changes)
    return data


def test_merge_gate_passes_when_checks_succeeded_on_up_to_date_branch():
    assert merge_pr.problems(pull_request(), contains_base=True) == []


@pytest.mark.parametrize(
    "check",
    [
        {"name": "check", "status": "COMPLETED", "conclusion": "FAILURE"},
        {"name": "check", "status": "COMPLETED", "conclusion": "CANCELLED"},
        {"name": "check", "status": "IN_PROGRESS", "conclusion": ""},
        {"name": "check", "status": "QUEUED", "conclusion": None},
    ],
)
def test_merge_gate_blocks_failed_or_unfinished_checks(check):
    found = merge_pr.problems(pull_request(statusCheckRollup=[check]), contains_base=True)
    assert len(found) == 1
    assert "check" in found[0]


def test_merge_gate_blocks_one_failure_among_successes():
    checks = [
        {"name": "check", "status": "COMPLETED", "conclusion": "SUCCESS"},
        {"name": "other", "status": "COMPLETED", "conclusion": "FAILURE"},
    ]
    found = merge_pr.problems(pull_request(statusCheckRollup=checks), contains_base=True)
    assert len(found) == 1
    assert "other" in found[0]


def test_merge_gate_blocks_pull_request_without_any_check():
    # 검사가 하나도 없으면 통과가 아니라 미확인이다.
    found = merge_pr.problems(pull_request(statusCheckRollup=[]), contains_base=True)
    assert len(found) == 1


def test_merge_gate_blocks_branch_that_lacks_current_base():
    # main이 앞서 있으면 CI는 옛 main과 겹쳐 돈 것이다. 통과든 실패든 지금의 결과가 아니다.
    found = merge_pr.problems(pull_request(), contains_base=False)
    assert len(found) == 1
    assert "main" in found[0]


def test_merge_gate_blocks_closed_pull_request_and_other_base():
    assert merge_pr.problems(pull_request(state="MERGED"), contains_base=True)
    assert merge_pr.problems(pull_request(baseRefName="track/a-portal"), contains_base=True)
