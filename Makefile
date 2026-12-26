# Every recipe is one plain command, so it works with cmd, PowerShell and sh.
# The README lists the same commands for people without make.

SONG ?=
MODE ?=
DATASET ?=
COMPARE ?=
MM = uv run music-maker
OPTIONS = $(if $(MODE),--mode $(MODE))
NEED_SONG = $(if $(SONG),,$(error Add the song: make $@ SONG="path/to/song.mp3"))
comma := ,

# The same commands in a container. GPU=1 or GPU=0 decides whether it gets the
# NVIDIA GPU; without either, Docker is asked, and only for these commands.
GPU ?=
DOCKER ?=
DOCKER_TARGETS = docker-setup docker-login docker-doctor docker-models docker-studio docker-run docker-auto \
	docker-dev docker-test docker-server docker-server-stop docker-server-password
ifneq ($(filter 1,$(DOCKER))$(filter docker-%,$(MAKECMDGOALS)),)
ifeq ($(GPU),)
GPU := $(if $(findstring nvidia.com/gpu,$(shell docker info --format "{{json .DiscoveredDevices}}")),1,0)
endif
# Compose reads MM_WORKSPACE, MM_MODELS and MM_PORT from the environment or from a file named .env.
export MM_HERE := $(CURDIR)/
# On Linux, files made in the container belong to whoever started it.
ifneq ($(OS),Windows_NT)
export MM_USER ?= $(shell id -u):$(shell id -g)
endif
endif
COMPOSE = docker compose -f compose.yaml $(if $(filter 1,$(GPU)),-f compose.gpu.yaml)
IN_CONTAINER = $(COMPOSE) run --rm app
IN_SERVER = $(COMPOSE) run --rm server

.DEFAULT_GOAL := help
.PHONY: help setup doctor models studio run auto status evaluate test test-browser lint clean dev installer \
	server server-password funnel-on funnel-off $(DOCKER_TARGETS)

# $(info) is part of make, so help works without any shell.
help:
	$(info make setup                 install everything the project needs)
	$(info make doctor                check ffmpeg$(comma) Node$(comma) GPU$(comma) disk and model access)
	$(info make models                download all models now$(comma) about 7 GB)
	$(info make studio                open the studio in the browser)
	$(info make run SONG=path         make a tab in the terminal$(comma) confirming the uncertain choices)
	$(info make auto SONG=path        make a tab without questions)
	$(info make status                list songs and their progress)
	$(info make evaluate              measure accuracy on songs with known notes; DATASET=babyslakh or guitarset)
	$(info make test                  run the tests)
	$(info make test-browser          try the studio in Chrome$(comma) without the models)
	$(info make dev                   start everything here with live reload$(comma) to work on the project)
	$(info make installer             make the Windows installer$(comma) in installer/)
	$(info make lint                  check the code style)
	$(info make clean                 delete intermediate results$(comma) never songs or tabs)
	$(info )
	$(info For other people too$(comma) who sign in from their browser. See "For other people" in the README:)
	$(info make docker-server        start the server in a container$(comma) which starts again with the computer)
	$(info make docker-server-stop   stop it)
	$(info make server               the same without Docker$(comma) until Ctrl+C)
	$(info make funnel-on            put it on the internet with Tailscale; make funnel-off takes it off)
	$(info make server-password      change the admin's password$(comma) with the server closed; also docker-server-password)
	$(info )
	$(info With Docker instead of uv$(comma) Node and ffmpeg. DOCKER=1 also works: make dev DOCKER=1. GPU=0 uses the CPU:)
	$(info make docker-setup          build the container)
	$(info make docker-login          sign in to Hugging Face)
	$(info make docker-studio         open the studio at http://127.0.0.1:4310)
	$(info make docker-run SONG=path  make a tab in the terminal; the song must be in data/)
	$(info make docker-dev            start everything with live reload at http://127.0.0.1:4311)
	$(info make docker-doctor$(comma) docker-models$(comma) docker-auto$(comma) docker-test: as above)
	$(info )
	$(info Put quotes around a path with spaces. Add MODE=fast for a quicker draft.)

# DOCKER=1 does the same in the container, for example: make dev DOCKER=1
ifeq ($(DOCKER),1)
setup: docker-setup
doctor: docker-doctor
models: docker-models
studio: docker-studio
dev: docker-dev
run: docker-run
auto: docker-auto
test: docker-test
server: docker-server
server-password: docker-server-password
else
setup:
	uv sync
	npm ci --prefix exporter
	npm ci --prefix web
	npm run build --prefix web
	$(MM) ffmpeg

doctor:
	$(MM) doctor

models:
	$(MM) models

studio:
	$(MM) studio

dev:
	$(MM) studio --dev

server:
	$(MM) server-password --missing
	$(MM) server

server-password:
	$(MM) server-password

run:
	$(NEED_SONG)$(MM) run "$(SONG)" $(OPTIONS)

auto:
	$(NEED_SONG)$(MM) run "$(SONG)" $(OPTIONS) --auto

test:
	uv run pytest -q
	npm test --prefix web
endif

funnel-on:
	$(MM) funnel on

funnel-off:
	$(MM) funnel off

status:
	$(MM) status

evaluate:
	$(MM) evaluate $(if $(DATASET),--dataset $(DATASET)) $(if $(COMPARE),--compare $(COMPARE))

test-browser:
	npm run build --prefix web
	npm run e2e --prefix web

lint:
	uv run ruff check .

clean:
	$(MM) clean

installer:
	npm ci --prefix exporter
	npm ci --prefix web
	npm run build --prefix web
	uv run python packaging/build.py --installer

docker-setup:
	$(COMPOSE) build

docker-login:
	$(COMPOSE) run --rm --entrypoint hf app auth login

docker-doctor:
	$(IN_CONTAINER) doctor

docker-models:
	$(IN_CONTAINER) models

docker-studio:
	$(COMPOSE) up

docker-run:
	$(NEED_SONG)$(IN_CONTAINER) run "$(SONG)" $(OPTIONS)

docker-auto:
	$(NEED_SONG)$(IN_CONTAINER) run "$(SONG)" $(OPTIONS) --auto

docker-server:
	$(info When this ends$(comma) the server is at http://127.0.0.1:$(or $(MM_PORT),4310). make funnel-on puts it on the internet.)
	$(IN_SERVER) server-password --missing
	$(COMPOSE) up --detach --wait server

docker-server-stop:
	$(COMPOSE) stop server

docker-server-password:
	$(IN_SERVER) server-password

docker-dev:
	$(COMPOSE) -f compose.dev.yaml up --build --watch

docker-test:
	docker build --target dev -t music-maker:dev .
	docker run --rm --entrypoint python music-maker:dev -m pytest -q
	docker run --rm --entrypoint npm music-maker:dev test --prefix web
