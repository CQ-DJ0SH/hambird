# The C firmware on a desk: `make test` runs the tests of the core, `make host` builds the unit without hardware
# (build/hambird-unit-host). The firmware for the Pico 2 W is built with CMake, see README.md.
CC ?= cc
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Wno-missing-field-initializers
CORE = core/sha256.c core/json.c core/protocol.c core/link.c core/sx126x.c core/unit.c core/setup.c

test: build/test_core
	./build/test_core

build/test_core: $(CORE) core/hb.h host/fake_radio.c tests/test_core.c tests/vectors.py
	@mkdir -p build
	python3 tests/vectors.py > tests/vectors.h
	$(CC) $(CFLAGS) -o $@ $(CORE) host/fake_radio.c tests/test_core.c -lm

host: build/hambird-unit-host

build/hambird-unit-host: $(CORE) core/hb.h host/fake_radio.c host/hal_host.c host/main.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(CORE) host/fake_radio.c host/hal_host.c host/main.c -lm

clean:
	rm -rf build tests/vectors.h

.PHONY: test host clean
