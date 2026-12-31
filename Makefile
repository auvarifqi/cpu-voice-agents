PROFILE ?= balanced
export PROFILE
LANGUAGE ?= en
export VELA_LANGUAGE := $(LANGUAGE)
export PATH := $(CURDIR)/.tools/node/bin:$(CURDIR)/.tools:$(CURDIR)/.venv/bin:$(PATH)
export UV_PYTHON_INSTALL_DIR := $(CURDIR)/.tools/python
export UV_HTTP_TIMEOUT := 600
export HF_HOME := $(CURDIR)/models/hub
.PHONY: setup download-models run test benchmark benchmark-tts benchmark-llm build e2e
setup:
	bash scripts/setup.sh

download-models:
ifeq ($(PROFILE)-$(LANGUAGE),reference-en)
	@test -d .venv/lib/python3.11/site-packages/pocket_tts || uv sync --frozen --extra pocket
endif
	.venv/bin/python -m backend.assets $(PROFILE) --language $(LANGUAGE)

build:
	npm --prefix frontend run build

run: download-models
	.venv/bin/python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log

test:
	.venv/bin/python -m pytest -q
	npm --prefix frontend test

e2e:
	npm --prefix frontend run e2e

benchmark benchmark-tts benchmark-llm:
	.venv/bin/python -m benchmarks.run $@

.PHONY: test-live
test-live:
	cd frontend && VELA_LIVE=1 npx playwright test e2e/live.spec.ts

.PHONY: run-tts download-tts
download-tts:
	.venv/bin/python -m backend.assets tts --language $(LANGUAGE)

run-tts: download-tts
	VELA_TTS_ONLY=1 PROFILE=balanced .venv/bin/python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log
