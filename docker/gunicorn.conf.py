"""Gunicorn 설정.

스레드 방식 워커를 쓴다. 요청의 대부분이 DB를 기다리는 일이라 스레드가 맞다.

수는 함께 정했다. 스레드마다 DB 연결을 하나씩 쓴다.
- web: 워커 2 x 스레드 4 = 8
- worker: Celery 동시 실행 2 (compose.yaml)
- scheduler: 1
- init과 관리 명령: 1
합쳐서 많아야 12개이고 PostgreSQL의 기본 한도(100) 안이다. 수를 늘릴 때는 이 합을 다시 센다.
"""

bind = "0.0.0.0:8000"
worker_class = "gthread"
workers = 2
threads = 4
# 메일은 요청 안에서 보내지 않는다. 오래 걸리는 요청은 Sheets 내보내기다.
# Sheets 내보내기는 Google 호출마다 타임아웃을 걸어 스스로 25초 안에 끝낸다. Nginx가
# 응답을 기다리는 시간(35초)보다 짧다.
# timeout은 요청 하나의 제한 시간이 아니다. 워커가 이 시간 동안 조용하면 죽은 것으로
# 보고 다시 띄우는 값이다. 스레드 방식(gthread)의 워커는 요청을 처리하는 동안에도 계속
# 신호를 보내므로, 긴 요청이 이 값으로 끊기지 않는다. 긴 요청은 앱이 스스로 끝내야 한다.
timeout = 30
graceful_timeout = 30
accesslog = "-"
errorlog = "-"
# 접근 로그에 쿼리 문자열을 남기지 않는다. 검색어(q)에 이름이나 이메일이 들어 있다.
access_log_format = '%(h)s "%(m)s %(U)s" %(s)s %(b)s %(L)ss'
