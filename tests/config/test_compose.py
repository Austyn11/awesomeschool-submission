"""compose.yaml이 이 컴퓨터에 여는 포트와 DB의 로그 설정."""

from django.conf import settings

COMPOSE = (settings.BASE_DIR / "compose.yaml").read_text()


def test_host_ports_can_be_changed_and_database_avoids_5432():
    # 평가자의 컴퓨터에 PostgreSQL이 이미 있어도 첫 실행이 막히지 않는다.
    assert '"127.0.0.1:${POSTGRES_PORT:-54329}:5432"' in COMPOSE
    assert '"${WEB_PORT:-8000}:80"' in COMPOSE
    assert '"127.0.0.1:${MAILPIT_PORT:-8025}:8025"' in COMPOSE


def test_default_database_port_matches_compose():
    assert (
        'env_int("POSTGRES_PORT", 54329)' in (settings.BASE_DIR / "config/settings.py").read_text()
    )


def test_data02_database_does_not_log_failing_rows_or_statements():
    assert "log_error_verbosity=terse" in COMPOSE
    assert "log_min_error_statement=panic" in COMPOSE


def _service(name: str) -> str:
    """compose.yaml에서 서비스 하나의 글자. 들여쓰기 두 칸의 이름에서 다음 이름 앞까지다."""
    start = COMPOSE.index(f"\n  {name}:\n")
    rest = COMPOSE[start + 1 :]
    lines = rest.splitlines()
    block = [lines[0]]
    for line in lines[1:]:
        if line and not line.startswith("    ") and not line.startswith("  #"):
            break
        block.append(line)
    return "\n".join(block)


def test_google_key_is_given_to_the_web_server_only():
    # Sheets 내보내기는 웹 서버가 요청 안에서 실행한다. 다른 컨테이너는 키를 볼 일이 없다.
    shared = COMPOSE[COMPOSE.index("x-app:") : COMPOSE.index("\nservices:")]
    assert "GOOGLE_" not in shared
    assert "secrets" not in shared

    web = _service("web")
    assert "GOOGLE_SHEETS_SPREADSHEET_ID" in web
    assert "GOOGLE_SERVICE_ACCOUNT_FILE" in web
    assert "./secrets:/app/secrets:ro" in web
    for name in ("init", "worker", "scheduler"):
        block = _service(name)
        assert "GOOGLE_" not in block, name
        assert "secrets" not in block, name


def test_mailpit_image_is_pinned():
    assert "axllent/mailpit:v1.34.0" in COMPOSE
    assert ":latest" not in COMPOSE


def test_local_run_seeds_demo_data_by_default():
    # 평가자의 첫 실행에는 샘플 데이터가 들어간다. 끄려면 SEED_DEMO=0을 준다.
    assert "SEED_DEMO: ${SEED_DEMO:-1}" in COMPOSE


def test_proxy_count_reaches_the_containers():
    # 요청 수 제한이 요청자의 주소를 세려면 앞에 선 프록시의 수를 알아야 한다.
    # .env에 적은 값이 컨테이너까지 가야 한다.
    shared = COMPOSE[COMPOSE.index("x-app:") : COMPOSE.index("\nservices:")]
    assert "NUM_PROXIES: ${NUM_PROXIES:-1}" in shared
