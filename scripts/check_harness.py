#!/usr/bin/env python3
"""문서와 테스트의 연결을 확인한다.

    python3 scripts/check_harness.py [--root 저장소 경로]

`docs/verification.md`의 규칙 식별자 표가 기준이다.

항상 실패로 보는 것:
- 표에 같은 식별자가 두 번 있다.
- 테스트 이름이 표에 없는 식별자를 가리킨다(`test_app99_...`인데 APP-99가 없다).
- 표의 "테스트" 열이 없는 테스트 파일을 가리킨다.
- 표가 가리키는 파일에 그 규칙의 이름으로 시작하는 테스트가 없다(APP-06이면
  `test_app06_...`). 같은 이름의 파일이 여러 폴더에 있으면 그중 하나에 있으면 된다.

실패로 보지 않는 것:
- 아직 테스트가 없는 규칙. 갈래가 채울 자리다. 목록만 알려 준다.

이 검사는 연결만 확인한다. 테스트가 규칙을 제대로 검증하는지는 코드 검토와 실행 결과로
판단한다.
"""

import argparse
import pathlib
import re
import sys

ROW = re.compile(r"^\| ([A-Z]+-\d{2}) \|[^|]*\|([^|]*)\|\s*$", re.M)
TEST_NAME = re.compile(r"^\s*(?:async\s+)?def test_([a-z]+)(\d{2})_", re.M)
TEST_FILE = re.compile(r"\btest_[a-z0-9_]+\b")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(pathlib.Path(__file__).resolve().parents[1]))
    root = pathlib.Path(parser.parse_args().root)

    table = (root / "docs/verification.md").read_text(encoding="utf-8")
    rows = ROW.findall(table)
    problems: list[str] = []

    ids = [rule for rule, _ in rows]
    for rule in sorted({rule for rule in ids if ids.count(rule) > 1}):
        problems.append(f"표에 {rule}가 두 번 있습니다.")

    # 같은 이름의 파일이 여러 폴더에 있다(test_pages, test_api). 이름마다 모두 모은다.
    test_files: dict[str, list[pathlib.Path]] = {}
    rules_in_file: dict[str, set[str]] = {}
    for path in sorted((root / "tests").rglob("test_*.py")):
        test_files.setdefault(path.stem, []).append(path)
        found = TEST_NAME.findall(path.read_text(encoding="utf-8"))
        rules_in_file.setdefault(path.stem, set()).update(
            f"{prefix.upper()}-{number}" for prefix, number in found
        )
    known = set(ids)
    without_tests = []
    for rule, cell in rows:
        referenced = TEST_FILE.findall(cell)
        if not referenced:
            without_tests.append(rule)
        for name in referenced:
            if name not in test_files:
                problems.append(f"{rule}: 표가 가리키는 테스트 파일이 없습니다: {name}")
            elif rule not in rules_in_file[name]:
                prefix = "test_" + rule.replace("-", "").lower() + "_"
                problems.append(
                    f"{rule}: 표가 가리키는 {name}에 {prefix}로 시작하는 테스트가 없습니다."
                )

    for paths in test_files.values():
        for path in paths:
            for prefix, number in TEST_NAME.findall(path.read_text(encoding="utf-8")):
                rule = f"{prefix.upper()}-{number}"
                if rule not in known:
                    relative = path.relative_to(root)
                    problems.append(f"{relative}: 테스트 이름이 표에 없는 {rule}를 가리킵니다.")

    if problems:
        print("문서와 테스트의 연결이 어긋났습니다:")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print(f"규칙 {len(known)}개와 테스트의 연결이 맞습니다.")
    if without_tests:
        print("아직 테스트 파일이 없는 규칙: " + ", ".join(without_tests))
    return 0


if __name__ == "__main__":
    sys.exit(main())
