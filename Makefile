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
	$(MAKE) native-if-available

download-models:
ifeq ($(PROFILE)-$(LANGUAGE),reference-en)
	@test -d .venv/lib/python3.11/site-packages/pocket_tts || uv sync --frozen --extra pocket
endif
	.venv/bin/python -m backend.assets $(PROFILE) --language $(LANGUAGE)

build:
	npm --prefix frontend run build

run: download-models
	.venv/bin/python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log

test: native-if-available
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

.PHONY: native native-if-available benchmark-audio
native:
	PYO3_PYTHON="$(CURDIR)/.venv/bin/python" cargo build --locked --release --manifest-path native/Cargo.toml --target-dir native/target
	@case "$$(uname -s)" in Darwin) ext=dylib ;; Linux) ext=so ;; *) exit 1 ;; esac; \
	  cp "native/target/release/lib_vela_audio.$$ext" backend/_vela_audio.new.so && mv backend/_vela_audio.new.so backend/_vela_audio.so
	.venv/bin/python -c 'from backend import _vela_audio'

native-if-available:
	@if command -v cargo >/dev/null; then $(MAKE) native; else echo "Using NumPy audio (Cargo unavailable)"; fi

benchmark-audio: native
	.venv/bin/python -m benchmarks.audio
