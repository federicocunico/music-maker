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

.DEFAULT_GOAL := help
.PHONY: help setup doctor models studio run auto status evaluate test test-browser lint clean dev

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
	$(info make dev                   open the studio with live reload$(comma) to work on its pages)
	$(info make lint                  check the code style)
	$(info make clean                 delete intermediate results$(comma) never songs or tabs)
	$(info Put quotes around a path with spaces. Add MODE=fast for a quicker draft.)

setup:
	uv sync
	npm ci --prefix exporter
	npm ci --prefix web
	npm run build --prefix web

doctor:
	$(MM) doctor

models:
	$(MM) models

studio:
	$(MM) studio

dev:
	$(MM) studio --dev

run:
	$(NEED_SONG)$(MM) run "$(SONG)" $(OPTIONS)

auto:
	$(NEED_SONG)$(MM) run "$(SONG)" $(OPTIONS) --auto

status:
	$(MM) status

evaluate:
	$(MM) evaluate $(if $(DATASET),--dataset $(DATASET)) $(if $(COMPARE),--compare $(COMPARE))

test:
	uv run pytest -q
	npm test --prefix web

test-browser:
	npm run build --prefix web
	npm run e2e --prefix web

lint:
	uv run ruff check .

clean:
	$(MM) clean
