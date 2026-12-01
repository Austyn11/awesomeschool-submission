"""API 문서(/api/docs/)가 요청과 응답을 빠짐없이 담는지.

APIView는 serializer_class가 없어서 drf-spectacular가 요청과 응답을 추측하지 못한다.
뷰의 메서드마다 @extend_schema로 적는다. 빠뜨리면 문서 생성이 경고를 내고 여기서 걸린다.
"""

import os

import pytest
from django.core.management import CommandError, call_command


def generate(*options):
    call_command("spectacular", "--fail-on-warn", "--file", os.devnull, *options)


def test_api_docs_are_generated_without_warnings():
    generate()


def test_api_docs_check_catches_view_without_schema():
    # 검사가 실제로 잡는지 본다. 테스트용 주소에는 요청과 응답을 적지 않은 뷰가 있다.
    with pytest.raises(CommandError):
        generate("--urlconf", "tests.common.urls")


def test_api_docs_have_title_version_and_description(client):
    # 문서는 로그인 없이 열린다. 평가자가 바로 볼 수 있다.
    response = client.get("/api/schema/", {"format": "json"})

    assert response.status_code == 200
    info = response.json()["info"]
    assert info["title"] == "교육 신청 관리 API"
    assert info["version"] == "1.0.0"
    assert "담당자" in info["description"]


def test_api_docs_page_loads_a_pinned_script_version(client):
    # 버전을 고정하지 않으면 평가하는 날에 다른 스크립트가 받아질 수 있다.
    page = client.get("/api/docs/").content.decode()

    assert "swagger-ui-dist@5.17.14/swagger-ui-bundle.js" in page
    assert "@latest" not in page
