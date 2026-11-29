#!/bin/sh
# 일회성 초기화. 이 컨테이너가 성공한 뒤에 web, worker, scheduler가 시작한다.
# 워커나 스케줄러가 먼저 떠서 아직 없는 표를 조회하는 일을 막는다.
set -eu

python manage.py migrate --noinput

# 샘플 데이터 명령은 샘플 데이터 갈래(E)가 만든다. 그 갈래를 합칠 때 이 확인을 지운다.
if python manage.py help seed_demo >/dev/null 2>&1; then
    python manage.py seed_demo
else
    echo "seed_demo 명령이 아직 없습니다. 샘플 데이터를 넣지 않습니다."
fi

python manage.py collectstatic --noinput
