#!/usr/bin/env python3
"""풀 리퀘스트를 합친다. 합쳐도 되는지 먼저 확인한다(make merge PR=<번호>).

합치지 않는 경우:
- 풀 리퀘스트가 열려 있지 않거나 main으로 가는 것이 아니다.
- 브랜치가 지금의 main을 담고 있지 않다. CI는 풀 리퀘스트를 그때의 main과 겹쳐 돌리므로,
  main이 앞서 있으면 통과든 실패든 지금 합칠 결과를 본 것이 아니다. main을 브랜치에 합쳐
  받은 뒤 CI를 다시 돌린다.
- 끝 커밋의 검사가 하나라도 실패했거나 끝나지 않았다. 검사가 하나도 없는 것도 통과가 아니다.

확인을 통과하면 병합 커밋을 남기는 방식으로 합친다. 합친 뒤 main에서 make check를 한 번
더 실행하는 것은 부르는 쪽의 일이다.
"""

import json
import subprocess
import sys

BASE = "main"
FIELDS = "state,baseRefName,headRefOid,statusCheckRollup"


def problems(pull_request: dict, *, contains_base: bool) -> list[str]:
    """합치면 안 되는 이유의 목록. 비어 있으면 합쳐도 된다."""
    found = []
    if pull_request.get("state") != "OPEN":
        found.append(f"풀 리퀘스트가 열려 있지 않습니다({pull_request.get('state')}).")
    if pull_request.get("baseRefName") != BASE:
        found.append(f"{BASE}으로 가는 풀 리퀘스트가 아닙니다({pull_request.get('baseRefName')}).")
    if not contains_base:
        found.append(
            f"브랜치가 지금의 {BASE}을 담고 있지 않습니다. {BASE}을 브랜치에 합쳐 받고 "
            "CI가 다시 통과한 뒤에 합칩니다."
        )
    checks = pull_request.get("statusCheckRollup") or []
    if not checks:
        found.append("끝 커밋에 검사 결과가 없습니다. 통과가 아니라 미확인입니다.")
    for check in checks:
        name = check.get("name") or check.get("context") or "이름 없는 검사"
        # 검사 실행(CheckRun)은 status와 conclusion을, 상태(StatusContext)는 state를 쓴다.
        result = check.get("conclusion") or check.get("state") or check.get("status") or "없음"
        if result != "SUCCESS":
            found.append(f"검사 {name}이(가) 통과하지 않았습니다({result}).")
    return found


def run(*command: str) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, check=False)


def main(arguments: list[str]) -> int:
    if len(arguments) != 1 or not arguments[0].isdigit():
        print("사용법: make merge PR=<번호>", file=sys.stderr)
        return 2
    number = arguments[0]

    viewed = run("gh", "pr", "view", number, "--json", FIELDS)
    if viewed.returncode != 0:
        print(viewed.stderr.strip(), file=sys.stderr)
        return 1
    pull_request = json.loads(viewed.stdout)

    fetched = run("git", "fetch", "--quiet", "origin", BASE, pull_request["headRefOid"])
    if fetched.returncode != 0:
        print(fetched.stderr.strip(), file=sys.stderr)
        return 1
    ancestor = run(
        "git", "merge-base", "--is-ancestor", f"origin/{BASE}", pull_request["headRefOid"]
    )

    found = problems(pull_request, contains_base=ancestor.returncode == 0)
    if found:
        print(f"풀 리퀘스트 {number}번을 합치지 않습니다.", file=sys.stderr)
        for problem in found:
            print(f"- {problem}", file=sys.stderr)
        return 1

    # 확인한 그 커밋만 합친다. 그사이 새 커밋이 올라왔으면 gh가 거절한다.
    merged = run(
        "gh", "pr", "merge", number, "--merge", "--match-head-commit", pull_request["headRefOid"]
    )
    print((merged.stdout + merged.stderr).strip())
    return merged.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
