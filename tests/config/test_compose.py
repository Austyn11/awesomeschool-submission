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
