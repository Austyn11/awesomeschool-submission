#!/usr/bin/env bash
# 바뀐 파일이 그 갈래의 담당 경로 안에 있는지 확인한다.
#
#   scripts/check_ownership.sh <갈래> [기준 브랜치=main]
#       기준 브랜치 이후의 커밋, 아직 커밋하지 않은 변경, 새로 만든 파일을 모두 본다.
#   scripts/check_ownership.sh --staged <갈래>
#       커밋하려고 올려 둔 변경만 본다(커밋 전 훅이 쓴다).
#   scripts/check_ownership.sh --paths <갈래> <경로>...
#       git을 보지 않고 주어진 경로만 본다(편집 전 훅이 쓴다).
#
# <갈래>는 a~f 또는 auto다. auto는 브랜치 이름(track/a-portal이면 a)에서 읽고,
# 갈래 브랜치가 아니면 제한 없이 통과시킨다.
#
# 담당 경로의 원본은 scripts/ownership/<갈래>.txt다. 한 줄에 패턴 하나다.
# 수정뿐 아니라 추가, 삭제, 이름 변경도 본다. 이름 변경은 이전 경로와 새 경로를 모두 본다.
# 벗어난 파일이 있으면 그 목록을 출력하고 1로 끝난다.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

mode="all"
case "${1:-}" in
  --staged) mode="staged"; shift ;;
  --paths) mode="paths"; shift ;;
esac

track="${1:?갈래를 지정하세요 (a~f 또는 auto)}"
shift

if [ "$track" = "auto" ]; then
  branch="$(git -C "$ROOT" branch --show-current 2>/dev/null || true)"
  case "$branch" in
    track/?-*) track="${branch#track/}"; track="${track%%-*}" ;;
    *) exit 0 ;;  # 갈래 브랜치가 아니면 담당 경로 제한이 없다
  esac
fi

patterns_file="$ROOT/scripts/ownership/$track.txt"
if [ ! -f "$patterns_file" ]; then
  echo "담당 경로 파일이 없습니다: $patterns_file" >&2
  exit 2
fi

# --no-renames: 이름 변경을 삭제와 추가로 풀어서, 이전 경로도 목록에 나오게 한다.
case "$mode" in
  paths)
    changed="$(printf '%s\n' "$@")"
    ;;
  staged)
    changed="$(git -C "$ROOT" diff --cached --name-only --no-renames)"
    ;;
  all)
    base="${1:-main}"
    changed="$(
      git -C "$ROOT" diff --name-only --no-renames "$base"...HEAD
      git -C "$ROOT" diff --name-only --no-renames HEAD
      git -C "$ROOT" ls-files --others --exclude-standard
    )"
    ;;
esac

is_owned() {
  local file="$1" pattern
  while IFS= read -r pattern; do
    [ -z "$pattern" ] && continue
    # shellcheck disable=SC2254
    case "$file" in
      $pattern) return 0 ;;
    esac
  done < "$patterns_file"
  return 1
}

violations=0
while IFS= read -r file; do
  [ -z "$file" ] && continue
  if ! is_owned "$file"; then
    [ "$violations" -eq 0 ] && echo "갈래 $track 의 담당 경로를 벗어난 파일:"
    echo "  $file"
    violations=$((violations + 1))
  fi
done <<< "$(printf '%s\n' "$changed" | sort -u)"

if [ "$violations" -gt 0 ]; then
  exit 1
fi
echo "갈래 $track: 바뀐 파일이 모두 담당 경로 안에 있습니다."
