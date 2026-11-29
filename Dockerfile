# 두 단계로 만든다. 빌드 도구(uv)는 실행 이미지에 넣지 않는다.

FROM python:3.13-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
# 잠금 파일대로만 설치한다. CI와 같은 파일을 쓴다.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev


FROM python:3.13-slim
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
# 루트가 아닌 사용자로 실행한다. 볼륨이 붙을 폴더를 그 사용자의 것으로 미리 만든다.
RUN useradd --uid 10001 --create-home app \
    && mkdir -p /app/staticfiles /app/media \
    && chown -R app:app /app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app . .
USER app
EXPOSE 8000
CMD ["gunicorn", "-c", "docker/gunicorn.conf.py", "config.wsgi:application"]
