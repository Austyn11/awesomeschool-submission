#!/usr/bin/env python3
"""편집 전 훅. 갈래 브랜치에서 담당 경로 밖의 파일을 고치려 하면 막는다.

Claude Code의 PreToolUse 훅으로 실행된다. 표준 입력으로 도구 호출 정보를 받고,
종료 코드 2와 표준 오류의 안내문으로 수정을 막는다.

판정은 scripts/check_ownership.sh에 맡긴다. 같은 기준을 커밋 전 훅과 CI도 쓴다.

이 훅은 완전한 통제가 아니다. 셸 명령으로 파일을 바꾸면 거치지 않는다. 고치는 순간에
알려 주는 것이 목적이고, 최종 판정은 커밋 전 훅과 CI가 git의 변경 내역으로 한다.
"""

import json
import os
import subprocess
import sys

MESSAGE = """이 파일은 지금 갈래의 담당 경로 밖에 있습니다: {path}

고치지 마세요. 다른 갈래나 공통 담당의 파일입니다(모델, 서비스, 조회 함수, 설정, 주소 설정, 문서 등).
- 꼭 필요한 변경이면 무엇을 왜 바꿔야 하는지 보고에 적으세요. 공통 담당이 고칩니다.
- 그 변경 없이 할 수 있는 작업은 계속 진행하세요.
담당 경로는 scripts/ownership/ 에 있습니다."""


def existing_directory(path: str) -> str:
    directory = os.path.dirname(os.path.abspath(path))
    while not os.path.isdir(directory):
        directory = os.path.dirname(directory)
    return directory


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    path = (payload.get("tool_input") or {}).get("file_path")
    if not path:
        return 0

    top = subprocess.run(
        ["git", "-C", existing_directory(path), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
    )
    if top.returncode != 0:
        return 0  # 저장소 밖의 파일
    root = os.path.realpath(top.stdout.strip())
    relative = os.path.relpath(os.path.realpath(os.path.abspath(path)), root)
    script = os.path.join(root, "scripts", "check_ownership.sh")
    if relative.startswith("..") or not os.path.isfile(script):
        return 0

    # 그 파일이 속한 작업 트리의 스크립트를 부른다. 갈래는 그 작업 트리의 브랜치에서 읽는다.
    result = subprocess.run(
        ["bash", script, "--paths", "auto", relative], capture_output=True, text=True
    )
    if result.returncode == 1:
        print(MESSAGE.format(path=relative), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
