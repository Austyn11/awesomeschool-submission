#!/bin/sh
# 일회성 초기화. 이 컨테이너가 성공한 뒤에 web, worker, scheduler가 시작한다.
# 워커나 스케줄러가 먼저 떠서 아직 없는 표를 조회하는 일을 막는다.
set -eu

python manage.py migrate --noinput

# 샘플 데이터. 이미 있는 것은 건드리지 않으므로 매번 실행해도 된다.
python manage.py seed_demo

python manage.py collectstatic --noinput
