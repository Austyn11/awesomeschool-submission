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


def test_mail_server_can_be_changed_and_defaults_to_mailpit():
    # 값을 주지 않으면 가짜 메일함으로 간다. 워커가 메일을 보내므로 모든 컨테이너가 같이 받는다.
    shared = COMPOSE[COMPOSE.index("x-app:") : COMPOSE.index("\nservices:")]
    for line in (
        "EMAIL_HOST: ${EMAIL_HOST:-mailpit}",
        'EMAIL_PORT: "${EMAIL_PORT:-1025}"',
        "EMAIL_USE_TLS: ${EMAIL_USE_TLS:-0}",
        "EMAIL_HOST_USER: ${EMAIL_HOST_USER:-}",
        "EMAIL_HOST_PASSWORD: ${EMAIL_HOST_PASSWORD:-}",
    ):
        assert line in shared, line


def test_copied_example_env_still_sends_to_mailpit():
    # README는 포트가 겹칠 때 .env.example을 .env로 복사하라고 한다. 그대로 복사해도
    # 메일 서버가 컨테이너 밖(localhost)을 가리키지 않게 주소와 포트를 비워 둔다.
    example = (settings.BASE_DIR / ".env.example").read_text()
    assert "\nEMAIL_HOST=\n" in example
    assert "\nEMAIL_PORT=\n" in example
    assert "\nEMAIL_HOST_PASSWORD=\n" in example


def test_static_files_are_revalidated_instead_of_cached_for_an_hour():
    # 정적 파일은 이름에 해시가 없다. 한 시간 캐시하면 다시 띄운 뒤에도 브라우저가 예전
    # 스크립트를 쓴다. 매번 바뀌었는지 묻게 하고(바뀌지 않았으면 304), 보안 헤더가 빠지지
    # 않도록 add_header가 아니라 expires로 건다.
    nginx = (settings.BASE_DIR / "docker/nginx/default.conf").read_text()
    static = nginx[nginx.index("location /static/") :]
    static = static[: static.index("}")]
    assert "expires -1;" in static
    assert "add_header" not in static
