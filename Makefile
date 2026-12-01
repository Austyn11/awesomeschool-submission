.PHONY: setup-dev up down logs db migrate test lint format scope-check harness-check check shell merge outage-check

# 사람, AI, CI가 같은 명령을 쓴다.

# .env가 있으면 그 값을 명령에 넘긴다(예: 포트가 겹칠 때의 POSTGRES_PORT, WEB_PORT).
-include .env
export

# 설정은 DJANGO_SECRET_KEY 없이는 뜨지 않는다. 이 컴퓨터에서 도는 명령(테스트, 마이그레이션)
# 에는 개발용 값을 넘긴다. .env에 값이 있으면 그 값을 쓴다. 저장소에 공개된 값이라 운영에는
# 쓰지 않는다. compose.yaml의 기본값과 같다.
ifeq ($(strip $(DJANGO_SECRET_KEY)),)
DJANGO_SECRET_KEY := dev-only-not-for-production
endif

setup-dev: ## 개발 도구를 설치하고 커밋 전 훅을 켠다. 작업 폴더마다 한 번
	uv sync
	git config core.hooksPath .githooks

up: ## 전체 환경을 컨테이너로 실행한다
	docker compose up --build -d

down: ## 컨테이너를 내린다
	docker compose down

logs: ## 로그를 본다
	docker compose logs -f --tail 100

db: ## 테스트가 쓰는 PostgreSQL만 띄운다
	docker compose up -d --wait db

migrate: ## 마이그레이션을 적용한다
	uv run python manage.py migrate

test: ## 테스트. PostgreSQL이 필요하다(make db). 예: make test TEST_ARGS=tests/portal
	uv run pytest -q $(TEST_ARGS)

lint: ## 코드 검사와 형식 검사
	uv run ruff check .
	uv run ruff format --check .

format: ## 형식을 자동으로 고친다
	uv run ruff check --fix .
	uv run ruff format .

scope-check: ## 바뀐 파일이 갈래의 담당 경로 안에 있는지 본다. 예: make scope-check TRACK=b
	bash scripts/check_ownership.sh $(or $(TRACK),auto) $(or $(BASE),main)

merge: ## 풀 리퀘스트를 합친다. CI가 통과했고 브랜치가 지금의 main을 담고 있을 때만. 예: make merge PR=12
	python3 scripts/merge_pr.py $(PR)

harness-check: ## 문서의 규칙 식별자와 테스트의 연결을 본다
	python3 scripts/check_harness.py

check: lint harness-check ## 검사, 문서 연결, 누락된 마이그레이션, import 규칙, 전체 테스트
	uv run python manage.py makemigrations --check --dry-run
	uv run lint-imports
	uv run pytest -q

outage-check: ## 장애 시나리오 확인. 별도의 한 벌을 띄워 Redis, 워커, 스케줄러, 메일 서버를 내렸다 올린다(한 시간쯤)
	scripts/check_outage.sh all

shell: ## Django 셸
	docker compose exec web python manage.py shell
