"""접근 로그의 형식.

두 가지를 함께 지킨다. 쿼리 문자열을 남기지 않는다(검색어에 이름이나 이메일이 들어 있다).
요청마다 걸린 시간을 남긴다(어느 주소가 느린지 알아야 병목을 찾는다. docs/aws.md 2절).
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
NGINX_CONF = (REPO_ROOT / "docker/nginx/default.conf").read_text(encoding="utf-8")
GUNICORN_CONF = (REPO_ROOT / "docker/gunicorn.conf.py").read_text(encoding="utf-8")


def nginx_log_format() -> str:
    return re.search(r"log_format\s+no_query\s+(.+?);", NGINX_CONF, re.DOTALL).group(1)


def test_nginx_access_log_uses_the_format_without_query_string():
    assert "access_log /var/log/nginx/access.log no_query;" in NGINX_CONF
    log_format = nginx_log_format()
    assert "$uri" in log_format
    # 쿼리 문자열이 든 변수를 쓰지 않는다.
    for variable in ("$request_uri", "$args", "$query_string", "$request ", "$http_referer"):
        assert variable not in log_format


def test_nginx_access_log_records_how_long_each_request_took():
    log_format = nginx_log_format()
    # 전체 시간과 앱이 답하는 데 걸린 시간. 둘의 차이가 앱 앞에서 기다린 시간이다.
    assert "$request_time" in log_format
    assert "$upstream_response_time" in log_format


def test_gunicorn_access_log_has_no_query_string_and_records_time():
    log_format = re.search(r"access_log_format = '(.+)'", GUNICORN_CONF).group(1)
    assert "%(U)s" in log_format  # 쿼리 문자열을 뺀 주소
    for variable in ("%(q)s", "%(r)s", "%(f)s"):
        assert variable not in log_format
    assert "%(L)s" in log_format  # 요청에 걸린 시간(초)
