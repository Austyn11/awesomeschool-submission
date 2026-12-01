#!/usr/bin/env bash
# 장애 시나리오 확인. Redis, 워커, 스케줄러, 메일 서버를 실제로 내리고 올려서 안내 메일의
# 예약이 살아남는지 본다. 열두 가지 시나리오와 각각이 확인하는 것은 docs/verification.md의
# "장애 시나리오"에 있다.
#
#   scripts/check_outage.sh all          네 묶음을 함께 돌린다(한 시간쯤)
#   scripts/check_outage.sh redis        묶음 하나만: redis, worker, scheduler, mail
#   scripts/check_outage.sh smoke        시작 확인만 한다(한 벌을 띄우고 메일 한 통, 1~2분)
#
# 평소 쓰는 컨테이너와 섞이지 않게 묶음마다 별도의 Compose 프로젝트와 포트로 한 벌을 띄우고,
# 끝나면 볼륨까지 지운다. 메일은 Mailpit으로만 보낸다. .env에 실제 메일 서버가 적혀 있어도
# 아래에서 값을 덮어쓰고, 컨테이너 안의 설정이 Mailpit이 아니면 시작하지 않는다.

set -u
cd "$(dirname "$0")/.."

GROUP="${1:-}"
OUT="${OUTAGE_OUT:-${TMPDIR:-/tmp}/outage-check}"
mkdir -p "$OUT"

TICK_SECONDS=600          # 정기 실행의 간격이자 큐에 든 작업의 만료 시간
WAIT_FOR_TICK=780         # 다음 정기 실행이 보내기를 기다리는 한도(간격 + 여유)

case "$GROUP" in
  redis) INDEX=1 ;;
  worker) INDEX=2 ;;
  scheduler) INDEX=3 ;;
  mail) INDEX=4 ;;
  smoke) INDEX=5 ;;
  all) INDEX=0 ;;
  *)
    echo "쓰는 법: scripts/check_outage.sh all|redis|worker|scheduler|mail|smoke" >&2
    exit 2
    ;;
esac

# ---------------------------------------------------------------------------
# 네 묶음을 함께 돌린다
# ---------------------------------------------------------------------------
if [ "$GROUP" = "all" ]; then
  echo "이미지를 한 번 만든다."
  docker compose build web >"$OUT/build.log" 2>&1 || { echo "이미지 만들기 실패: $OUT/build.log"; exit 1; }
  pids=()
  for group in redis worker scheduler mail; do
    "$0" "$group" >"$OUT/$group.log" 2>&1 &
    pids+=("$!")
    echo "묶음 $group 시작. 로그: $OUT/$group.log"
  done
  failed=0
  for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
  echo
  echo "===== 결과 ====="
  cat "$OUT"/results-redis.txt "$OUT"/results-worker.txt "$OUT"/results-scheduler.txt "$OUT"/results-mail.txt 2>/dev/null
  echo
  if [ "$failed" = 0 ] && ! grep -q "^FAIL" "$OUT"/results-*.txt 2>/dev/null; then
    echo "모두 통과"
    exit 0
  fi
  echo "실패가 있다. 로그: $OUT"
  exit 1
fi

# ---------------------------------------------------------------------------
# 묶음 하나: 한 벌을 띄운다
# ---------------------------------------------------------------------------
PROJECT="awesomeschool-outage-$GROUP"
WEB_PORT=$((18100 + INDEX))
MAILPIT_PORT=$((18200 + INDEX))
POSTGRES_PORT=$((18300 + INDEX))
RESULTS="$OUT/results-$GROUP.txt"
: >"$RESULTS"

dc() {
  # .env의 값보다 여기의 값이 앞선다. 메일은 Mailpit으로, 계정은 비운다.
  EMAIL_HOST=mailpit EMAIL_PORT=1025 EMAIL_USE_TLS=0 EMAIL_HOST_USER="" EMAIL_HOST_PASSWORD="" \
    DEFAULT_FROM_EMAIL=no-reply@example.com \
    GOOGLE_SHEETS_SPREADSHEET_ID="" GOOGLE_SERVICE_ACCOUNT_FILE="" SEED_DEMO=1 \
    WEB_PORT="$WEB_PORT" MAILPIT_PORT="$MAILPIT_PORT" POSTGRES_PORT="$POSTGRES_PORT" \
    docker compose -p "$PROJECT" "$@"
}

helper() { dc exec -T web python scripts/outage_helper.py "$@"; }

# JSON 한 줄에서 값 하나를 꺼낸다. 예: json "$line" "['id']"
json() { python3 -c "import json,sys; print(json.loads(sys.argv[1])$2)" "$1"; }

log() { echo "[$(date +%H:%M:%S)] $*"; }

record() { # record PASS|FAIL|INFO 번호 "설명"
  echo "$1 $2 $3" >>"$RESULTS"
  log "$1 시나리오 $2: $3"
}

check() { # check 번호 "설명" 명령...  (명령이 0을 돌려주면 통과)
  local number="$1" text="$2"
  shift 2
  if "$@"; then record PASS "$number" "$text"; else record FAIL "$number" "$text"; fi
}

# 받는 주소(outage-<tag>@example.com)로 Mailpit에 온 메일의 수
mails() {
  curl -s --max-time 5 "http://127.0.0.1:$MAILPIT_PORT/api/v1/search?query=to:outage-$1@example.com" |
    python3 -c "import json,sys; print(json.load(sys.stdin).get('messages_count', -1))" 2>/dev/null || echo -1
}

mails_are() { [ "$(mails "$1")" = "$2" ]; }

# 안내 기록의 값. kind는 auto|manual. 예: notice 12 manual status
notice() {
  json "$(helper state "$1")" "['notices']" |
    python3 -c "import ast,sys; rows=[r for r in ast.literal_eval(sys.stdin.read()) if r['kind']=='$2']; print(rows[-1]['$3'] if rows else 'none')"
}

# 메일이 도착한 직후에는 기록이 아직 적히는 중일 수 있어 잠깐 다시 본다.
notice_is() {
  local try
  for try in 1 2 3; do
    [ "$(notice "$1" "$2" "$3")" = "$4" ] && return 0
    sleep 4
  done
  return 1
}

notice_state_is() { [ "$(json "$(helper state "$1")" "['notice_state']")" = "$2" ]; }

wait_until() { # wait_until 초 명령...
  local limit="$1" started
  shift
  started=$(date +%s)
  until "$@"; do
    [ $(($(date +%s) - started)) -ge "$limit" ] && return 1
    sleep 5
  done
}

# 다음 정기 실행(매시 0, 10, 20...분)까지 남은 초
seconds_to_tick() { echo $((TICK_SECONDS - $(date +%s) % TICK_SECONDS)); }

sleep_past_tick() { # 정기 실행 한 번이 지나고 일을 마칠 만큼 기다린다
  local seconds=$(($(seconds_to_tick) + 60))
  log "정기 실행 한 번을 넘길 때까지 ${seconds}초 기다린다"
  sleep "$seconds"
}

cleanup() {
  log "한 벌을 내리고 볼륨을 지운다"
  dc down -v --remove-orphans >/dev/null 2>&1
}
trap cleanup EXIT

log "묶음 $GROUP: 프로젝트 $PROJECT, 포트 web $WEB_PORT, mailpit $MAILPIT_PORT, db $POSTGRES_PORT"
dc down -v --remove-orphans >/dev/null 2>&1
if ! dc up -d --wait >"$OUT/up-$GROUP.log" 2>&1; then
  record FAIL 0 "한 벌을 띄우지 못했다($OUT/up-$GROUP.log)"
  exit 1
fi

# 메일이 Mailpit으로 가는지 컨테이너 안의 설정으로 확인한다. 아니면 아무것도 하지 않는다.
GUARD="$(helper guard)"
if [ "$(json "$GUARD" "['email_host']")" != "mailpit" ] || [ "$(json "$GUARD" "['has_mail_account']")" != "False" ]; then
  record FAIL 0 "메일 서버가 Mailpit이 아니다. 시작하지 않는다"
  exit 1
fi
HOUR="$(json "$GUARD" "['hour']")"
# 자동 안내는 08시 이후에만 나간다. 자정을 넘기지 않을 시간에만 오늘 날짜의 자동 예약을 함께 본다.
if [ "$HOUR" -ge 8 ] && [ "$HOUR" -lt 22 ]; then WITH_AUTO=1; else WITH_AUTO=0; fi
log "메일은 Mailpit으로 간다. 지금 ${HOUR}시, 오늘 날짜의 자동 예약 확인: $WITH_AUTO"

new_app() { json "$(helper new "$@")" "['id']"; }

# ---------------------------------------------------------------------------
case "$GROUP" in
# ---------------------------------------------------------------------------
smoke)
  app=$(new_app smoke)
  result="$(helper manual-view "$app")"
  check 0 "수동 발송 요청이 202다" [ "$(json "$result" "['status']")" = 202 ]
  check 0 "메일 한 통이 Mailpit에 온다" wait_until 60 mails_are smoke 1
  check 0 "시도 횟수가 1이고 발송 완료다" notice_is "$app" manual status sent
  ;;

# ---------------------------------------------------------------------------
redis)
  log "시나리오 1: Redis를 짧게 내린다"
  dc stop redis >/dev/null 2>&1
  result="$(helper post s1a)"
  check 1 "Redis 없이 공개 API의 접수가 201이다" [ "$(json "$result" "['status']")" = 201 ]
  check 1 "접수한 신청의 자동 예약이 대기로 저장됐다" notice_is "$(json "$result" "['id']")" auto status pending
  app=$(new_app s1b)
  result="$(helper manual-view "$app")"
  check 1 "Redis 없이 수동 발송 요청이 202다(응답 $(json "$result" "['seconds']")초)" [ "$(json "$result" "['status']")" = 202 ]
  check 1 "기록은 대기로 남고 메일은 나가지 않았다" eval 'notice_is "$app" manual status pending && mails_are s1b 0'
  dc start redis >/dev/null 2>&1
  check 1 "Redis가 돌아온 뒤 다음 정기 실행이 한 통을 보낸다" wait_until "$WAIT_FOR_TICK" mails_are s1b 1
  check 1 "시도 횟수는 1이다" notice_is "$app" manual attempts 1

  log "시나리오 10: Redis를 10분 넘게 내린다"
  app=$(new_app s10)
  helper manual-service "$app" >/dev/null
  restarts_before=$(docker inspect -f '{{.RestartCount}}' "$(dc ps -q scheduler)")
  dc stop redis >/dev/null 2>&1
  log "11분 기다린다"
  sleep 660
  check 10 "Redis가 없는 동안 메일은 나가지 않았다" mails_are s10 0
  check 10 "스케줄러가 죽지 않고 돌고 있다" [ "$(docker inspect -f '{{.State.Running}}' "$(dc ps -q scheduler)")" = true ]
  record INFO 10 "스케줄러의 재시작 횟수: $restarts_before → $(docker inspect -f '{{.RestartCount}}' "$(dc ps -q scheduler)")"
  dc start redis >/dev/null 2>&1
  check 10 "Redis가 돌아오면 손대지 않아도 다음 정기 실행이 한 통을 보낸다" wait_until "$WAIT_FOR_TICK" mails_are s10 1
  check 10 "시도 횟수는 1이다" notice_is "$app" manual attempts 1
  ;;

# ---------------------------------------------------------------------------
worker)
  log "시나리오 2: 워커를 짧게 내린다"
  dc stop worker >/dev/null 2>&1
  app=$(new_app s2)
  result="$(helper manual-view "$app")"
  check 2 "워커 없이 수동 발송 요청이 202다" [ "$(json "$result" "['status']")" = 202 ]
  sleep 20
  check 2 "워커가 없는 동안 기록은 대기이고 메일은 나가지 않았다" eval 'notice_is "$app" manual status pending && mails_are s2 0'
  dc start worker >/dev/null 2>&1
  check 2 "워커가 돌아오면 큐에 있던 작업이 실행되어 한 통이 나간다" wait_until 90 mails_are s2 1
  check 2 "시도 횟수는 1이다" notice_is "$app" manual attempts 1

  log "시나리오 3: 같은 작업을 네 번 넣는다"
  app=$(new_app s3)
  notice_id=$(json "$(helper manual-service "$app")" "['notice']")
  helper enqueue "$notice_id" 4 >/dev/null
  check 3 "메일이 온다" wait_until 60 mails_are s3 1
  sleep 15
  check 3 "네 번 넣어도 메일은 한 통이고 시도 횟수는 1이다" eval 'mails_are s3 1 && notice_is "$app" manual attempts 1'

  log "시나리오 11: 워커를 10분 넘게 내린다"
  dc stop worker >/dev/null 2>&1
  app=$(new_app s11)
  helper manual-view "$app" >/dev/null
  log "11분 기다린다(큐에 든 작업의 만료 시간은 10분)"
  sleep 660
  check 11 "워커가 없는 동안 메일은 나가지 않았다" mails_are s11 0
  dc start worker >/dev/null 2>&1
  check 11 "워커가 돌아온 뒤 정기 실행이 보낸다" wait_until "$WAIT_FOR_TICK" mails_are s11 1
  sleep 30
  check 11 "쌓인 실행이 겹쳐도 메일은 한 통이고 시도 횟수는 1이다" eval 'mails_are s11 1 && notice_is "$app" manual attempts 1'
  record INFO 11 "워커가 버린 만료 작업의 수: $(dc logs worker 2>/dev/null | grep -ci 'revoked\|expired')"
  ;;

# ---------------------------------------------------------------------------
scheduler)
  log "시나리오 4: 스케줄러 없이 수동 발송"
  dc stop scheduler >/dev/null 2>&1
  app=$(new_app s4)
  helper manual-view "$app" >/dev/null
  check 4 "스케줄러 없이도 수동 발송은 30초 안에 나간다" wait_until 30 mails_are s4 1

  log "시나리오 5: 스케줄러 없이 정기 실행 한 번을 넘긴다"
  app=$(new_app s5)
  helper manual-service "$app" >/dev/null
  [ "$WITH_AUTO" = 1 ] && auto_app=$(new_app s5auto 0)
  sleep_past_tick
  check 5 "스케줄러가 없으면 대기 기록은 나가지 않고 그대로 남는다" eval 'mails_are s5 0 && notice_is "$app" manual status pending'
  dc start scheduler >/dev/null 2>&1
  check 5 "스케줄러가 돌아오면 다음 정기 실행이 한 통을 보낸다" wait_until "$WAIT_FOR_TICK" mails_are s5 1
  if [ "$WITH_AUTO" = 1 ]; then
    check 5 "오늘 날짜의 자동 예약도 나간다" eval 'mails_are s5auto 1 && notice_is "$auto_app" auto status sent'
  else
    record INFO 5 "오늘 날짜의 자동 예약은 보지 않았다(08시~22시에만 본다)"
  fi

  log "시나리오 12: 스케줄러를 20분 넘게 내린다"
  dc stop scheduler >/dev/null 2>&1
  log "21분 기다린다"
  sleep 1260
  app=$(new_app s12)
  helper manual-service "$app" >/dev/null
  dc start scheduler >/dev/null 2>&1
  sleep 60
  runs=$(dc logs --since 70s worker 2>/dev/null | grep -c 'applications.dispatch_contact_notices\[.*received')
  check 12 "올린 직후 1분 동안 정기 작업이 한 번 이하로 돈다(${runs}번)" [ "$runs" -le 1 ]
  check 12 "대기 기록은 정기 실행이 보낸다" wait_until "$WAIT_FOR_TICK" mails_are s12 1
  sleep 20
  check 12 "메일은 한 통이고 시도 횟수는 1이다" eval 'mails_are s12 1 && notice_is "$app" manual attempts 1'
  ;;

# ---------------------------------------------------------------------------
mail)
  log "시나리오 8 준비: 연락 가능 날짜가 어제인 신청에 대기 중인 자동 예약을 둔다"
  past_app=$(new_app s8 -1)

  log "시나리오 7: 메일 서버를 재시도가 끝날 때까지 내린다"
  dc stop mailpit >/dev/null 2>&1
  # 수동 안내는 한 번만 시도한다. 담당자가 결과를 보고 다시 누르기 때문이다.
  manual_app=$(new_app s7m)
  result="$(helper manual-view "$manual_app")"
  check 7 "메일 서버 없이 수동 발송 요청이 202다" [ "$(json "$result" "['status']")" = 202 ]
  check 7 "수동 안내는 한 번 시도하고 바로 실패로 굳는다" wait_until 60 eval 'notice_is "$manual_app" manual attempts 1 && notice_is "$manual_app" manual status failed'
  check 7 "수동 안내가 실패한 신청의 안내 메일 값은 실패다" notice_state_is "$manual_app" failed
  # 세 번까지 다시 시도하는 것은 자동 안내다. 연락 가능 날짜가 오늘인 자동 예약을 둔다.
  [ "$WITH_AUTO" = 1 ] && failed_app=$(new_app s7 0)

  sleep_past_tick
  log "시나리오 8: 날짜를 넘긴 대기 예약"
  check 8 "정기 실행이 지나도 시도하지 않았고 기록은 대기 그대로다" eval 'notice_is "$past_app" auto attempts 0 && notice_is "$past_app" auto status pending'
  check 8 "화면의 안내 메일 값은 실패로 계산된다" notice_state_is "$past_app" failed

  if [ "$WITH_AUTO" = 1 ]; then
    check 7 "자동 안내의 첫 시도가 실패로 기록되고 상태는 대기다" wait_until 120 eval 'notice_is "$failed_app" auto attempts 1 && notice_is "$failed_app" auto status pending'
    log "시나리오 7: 세 번의 시도가 끝나기를 기다린다(최대 25분)"
    check 7 "자동 안내는 세 번 시도한 뒤 실패로 굳는다" wait_until 1500 eval 'notice_is "$failed_app" auto attempts 3 && notice_is "$failed_app" auto status failed'
    check 7 "화면의 안내 메일 값은 실패다" notice_state_is "$failed_app" failed

    log "시나리오 6: 한 번 실패한 뒤 메일 서버를 올린다"
    retry_app=$(new_app s6 0)
    check 6 "다음 정기 실행의 첫 시도가 실패로 기록되고 상태는 대기다" wait_until "$WAIT_FOR_TICK" eval 'notice_is "$retry_app" auto attempts 1 && notice_is "$retry_app" auto status pending'
    record INFO 6 "기록된 오류 종류: $(notice "$retry_app" auto error)"
    dc start mailpit >/dev/null 2>&1
    check 6 "간격이 지난 뒤의 정기 실행이 다시 시도해 한 통을 보낸다" wait_until 1020 mails_are s6 1
    check 6 "시도 횟수는 2이고 발송 완료다" eval 'notice_is "$retry_app" auto attempts 2 && notice_is "$retry_app" auto status sent'
    check 7 "메일 서버가 돌아온 뒤의 정기 실행도 실패로 굳은 자동 안내는 다시 보내지 않는다" eval 'mails_are s7 0 && notice_is "$failed_app" auto attempts 3'
  else
    record INFO 6 "보지 않았다. 자동 안내의 재시도는 08시~22시에만 볼 수 있다"
    record INFO 7 "자동 안내의 세 번 시도는 보지 않았다(08시~22시에만 본다)"
    dc start mailpit >/dev/null 2>&1
    sleep_past_tick
  fi
  check 7 "실패로 굳은 수동 안내도 다시 보내지 않는다" eval 'mails_are s7m 0 && notice_is "$manual_app" manual attempts 1'
  check 8 "날짜를 넘긴 예약의 메일은 나가지 않았다" mails_are s8 0

  log "시나리오 9: 전부 내렸다가 올린다"
  app=$(new_app s9)
  helper manual-service "$app" >/dev/null
  [ "$WITH_AUTO" = 1 ] && auto_app=$(new_app s9auto 0)
  dc stop >/dev/null 2>&1
  sleep 10
  dc up -d --wait >>"$OUT/up-$GROUP.log" 2>&1
  check 9 "재시작한 뒤에도 기록이 남아 있다" [ "$(notice "$app" manual status)" != none ]
  check 9 "다음 정기 실행이 한 통을 보낸다" wait_until "$WAIT_FOR_TICK" mails_are s9 1
  check 9 "시도 횟수는 1이다" notice_is "$app" manual attempts 1
  if [ "$WITH_AUTO" = 1 ]; then
    check 9 "오늘 날짜의 자동 예약도 나간다" eval 'mails_are s9auto 1 && notice_is "$auto_app" auto status sent'
  else
    record INFO 9 "오늘 날짜의 자동 예약은 보지 않았다(08시~22시에만 본다)"
  fi
  ;;
esac

echo
cat "$RESULTS"
! grep -q "^FAIL" "$RESULTS"
