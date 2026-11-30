#!/usr/bin/env python3
"""명령 실행 전 훅. 검사를 건너뛰거나 기록을 덮어쓰는 git 명령을 막는다.

Claude Code의 PreToolUse 훅으로 실행된다. 표준 입력으로 도구 호출 정보를 받고,
종료 코드 2와 표준 오류의 안내문으로 실행을 막는다.

막는 것:
- 커밋 전 훅을 건너뛰는 커밋(`--no-verify`, `-n`)
- 강제 푸시(`--force`, `-f`, `--force-with-lease`)
- `main`에 직접 커밋하게 하는 환경변수(`ALLOW_MAIN_COMMIT`)
- 풀 리퀘스트를 바로 합치는 명령(`gh pr merge`). 합치기는 CI와 최신 여부를 확인하는
  `make merge PR=<번호>`로만 한다

이 훅은 완전한 통제가 아니다. 명령을 스크립트 파일에 넣어 실행하면 보지 못한다.
실행하는 순간에 알려 주는 것이 목적이다. 이 저장소에는 GitHub의 브랜치 보호가 걸려 있지
않다(비공개 저장소의 무료 요금제에서는 쓸 수 없다). 그래서 GitHub 화면의 병합 버튼은
막지 못한다. 합치기의 확인은 scripts/merge_pr.py가 한다.
"""

import json
import re
import shlex
import sys

SEPARATORS = {"&&", "||", ";", "|", "&"}

RULES = [
    (
        "commit",
        {"--no-verify", "-n"},
        "커밋 전 훅을 건너뛰지 않습니다. 훅이 실패하면 원인을 고칩니다.",
    ),
    (
        "push",
        {"--force", "-f", "--force-with-lease"},
        "강제 푸시를 하지 않습니다. 기록을 고쳐야 하면 새 커밋으로 고칩니다.",
    ),
]


MERGE_MESSAGE = (
    "풀 리퀘스트를 바로 합치지 않습니다. make merge PR=<번호>를 씁니다. "
    "CI가 통과했고 브랜치가 지금의 main을 담고 있을 때만 합칩니다."
)


def program_commands(command: str, program: str) -> list[list[str]]:
    """명령 줄에서 그 프로그램의 호출마다의 인자 목록을 뽑는다."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        tokens = command.split()
    calls: list[list[str]] = []
    current: list[str] = []
    for token in tokens:
        if token in SEPARATORS:
            calls.append(current)
            current = []
        else:
            current.append(token)
    calls.append(current)
    result = []
    for call in calls:
        # 앞에 붙은 환경변수 대입(이름=값)은 건너뛴다.
        while call and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", call[0]):
            call = call[1:]
        # 반복문과 조건문의 머리(do, then)에 붙은 호출도 본다.
        while call and call[0] in {"do", "then", "else", "time"}:
            call = call[1:]
        if call and call[0] == program:
            result.append(call[1:])
    return result


def is_pr_merge(arguments: list[str]) -> bool:
    """`gh pr merge`인가. `gh -R 저장소 pr merge`처럼 앞에 옵션이 있어도 찾는다."""
    words = []
    skip = False
    for argument in arguments:
        if skip:
            skip = False
            continue
        if argument in {"-R", "--repo"}:
            skip = True
            continue
        if argument.startswith("-"):
            continue
        words.append(argument)
    return words[:2] == ["pr", "merge"]


def subcommand(arguments: list[str]) -> tuple[str, list[str]]:
    """`git -C 경로 commit ...`처럼 앞에 붙은 전역 옵션을 넘기고 하위 명령을 찾는다."""
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument in {"-C", "-c", "--git-dir", "--work-tree"}:
            index += 2
            continue
        if argument.startswith("-"):
            index += 1
            continue
        return argument, arguments[index + 1 :]
    return "", []


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    command = (payload.get("tool_input") or {}).get("command") or ""
    if "git" not in command and "gh" not in command:
        return 0

    problems = []
    if any(is_pr_merge(arguments) for arguments in program_commands(command, "gh")):
        problems.append(MERGE_MESSAGE)
    if re.search(r"\bALLOW_MAIN_COMMIT=", command):
        problems.append("main에 직접 커밋하지 않습니다. 브랜치를 만들어 풀 리퀘스트로 합칩니다.")
    for arguments in program_commands(command, "git"):
        name, rest = subcommand(arguments)
        for target, flags, message in RULES:
            if name != target:
                continue
            # -m 뒤의 메시지처럼 값으로 쓰인 인자는 옵션이 아니다.
            options = set()
            skip = False
            for argument in rest:
                if skip:
                    skip = False
                    continue
                if argument in {"-m", "-F", "--message", "--file"}:
                    skip = True
                    continue
                options.add(argument)
            if options & flags:
                problems.append(message)

    if problems:
        print("이 명령은 실행하지 않습니다.", file=sys.stderr)
        for problem in dict.fromkeys(problems):
            print(f"- {problem}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
