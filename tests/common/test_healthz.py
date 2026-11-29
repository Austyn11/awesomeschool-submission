def test_healthz_returns_200(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.content == b"ok"


def test_healthz_answers_for_any_host(client):
    response = client.get("/healthz", HTTP_HOST="unknown.example")
    assert response.status_code == 200


def test_other_paths_still_reject_unknown_host(client):
    response = client.get("/anything/", HTTP_HOST="unknown.example")
    assert response.status_code == 400


def test_healthz_does_not_query_database(client):
    # DB 접근을 허용하지 않은 테스트다. 쿼리를 내면 pytest-django가 예외를 던진다.
    assert client.get("/healthz").status_code == 200
