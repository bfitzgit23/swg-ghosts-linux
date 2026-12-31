.PHONY: setup update start sync doctor check version hide-clutter test

setup:
	./bin/swg-ghosts setup

update:
	./bin/swg-ghosts update

start:
	./bin/swg-ghosts start

sync:
	./bin/swg-ghosts sync

doctor:
	./bin/swg-ghosts doctor

check:
	./bin/swg-ghosts check

version:
	./bin/swg-ghosts version

hide-clutter:
	./bin/swg-ghosts hide-clutter

test:
	./tests/run.sh
	python3 tests/proxy_loopback.py
	python3 tests/check_docs.py
