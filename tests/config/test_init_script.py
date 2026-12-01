"""초기화 스크립트(docker/init.sh). 샘플 데이터는 켰을 때만 넣는다."""

import os
import subprocess

import pytest
from django.conf import settings

SCRIPT = settings.BASE_DIR / "docker/init.sh"


def run_init(tmp_path, **env):
    """python을 가짜로 바꿔 스크립트를 실행하고, 부른 관리 명령의 이름을 순서대로 돌려준다."""
    log = tmp_path / "calls.txt"
    fake = tmp_path / "python"
    fake.write_text(f'#!/bin/sh\necho "$2" >> "{log}"\n')
    fake.chmod(0o755)
    clean = {key: value for key, value in os.environ.items() if key != "SEED_DEMO"}
    result = subprocess.run(
        ["sh", str(SCRIPT)],
        env={**clean, **env, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return log.read_text().split()


@pytest.mark.parametrize("value", ["1", "true"])
def test_init_seeds_demo_data_when_turned_on(tmp_path, value):
    assert run_init(tmp_path, SEED_DEMO=value) == ["migrate", "seed_demo", "collectstatic"]


@pytest.mark.parametrize("env", [{}, {"SEED_DEMO": "0"}, {"SEED_DEMO": ""}])
def test_init_skips_demo_data_unless_turned_on(tmp_path, env):
    # 샘플 계정의 비밀번호는 저장소에 공개돼 있다. 켜지 않은 환경에는 만들지 않는다.
    assert run_init(tmp_path, **env) == ["migrate", "collectstatic"]
