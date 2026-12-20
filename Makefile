# Every recipe is one plain command, so it works with cmd, PowerShell and sh.
# The README lists the same commands for people without make.

SONG ?=
MODE ?=
MM = uv run music-maker
OPTIONS = $(if $(MODE),--mode $(MODE))
NEED_SONG = $(if $(SONG),,$(error Add the song: make $@ SONG="path/to/song.mp3"))
comma := ,

.DEFAULT_GOAL := help
.PHONY: help setup doctor models run auto status test lint clean

# $(info) is part of make, so help works without any shell.
help:
	$(info make setup                 install everything the project needs)
	$(info make doctor                check ffmpeg$(comma) Node$(comma) GPU$(comma) disk and model access)
	$(info make models                download all models now$(comma) about 7 GB)
	$(info make run SONG=path         make a tab$(comma) confirming the uncertain choices)
	$(info make auto SONG=path        make a tab without questions)
	$(info make status                list songs and their progress)
	$(info make test                  run the tests)
	$(info make lint                  check the code style)
	$(info make clean                 delete intermediate results$(comma) never songs or tabs)
	$(info Put quotes around a path with spaces. Add MODE=fast for a quicker draft.)

setup:
	uv sync
	npm ci --prefix exporter

doctor:
	$(MM) doctor

models:
	$(MM) models

run:
	$(NEED_SONG)$(MM) run "$(SONG)" $(OPTIONS)

auto:
	$(NEED_SONG)$(MM) run "$(SONG)" $(OPTIONS) --auto

status:
	$(MM) status

test:
	uv run pytest -q

lint:
	uv run ruff check .

clean:
	$(MM) clean
