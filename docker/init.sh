#!/bin/sh
# 일회성 초기화. 이 컨테이너가 성공한 뒤에 web, worker, scheduler가 시작한다.
# 워커나 스케줄러가 먼저 떠서 아직 없는 표를 조회하는 일을 막는다.
set -eu

python manage.py migrate --noinput

# 샘플 데이터. SEED_DEMO를 켰을 때만 넣는다. 샘플 담당자 계정의 비밀번호가 저장소에
# 공개돼 있어서, 켜지 않은 환경(운영)에는 만들지 않는다. compose.yaml은 로컬 실행을 위해
# 기본으로 켠다. 이미 있는 것은 건드리지 않으므로 매번 실행해도 된다.
case "${SEED_DEMO:-0}" in
  1|true|yes)
    python manage.py seed_demo
    ;;
  *)
    echo "샘플 데이터를 넣지 않는다(SEED_DEMO가 꺼져 있다)."
    ;;
esac

python manage.py collectstatic --noinput
