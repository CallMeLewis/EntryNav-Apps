# EntryNav-Apps: BoostDeck, ShiftDeck, Bootmod3 Suite, MHD+ Suite and Engine Fault Codes for the EntryNav2 (ARMv7
# hard-float Linux, glibc 2.15).
#
#   make test        host tests: the apps' frame parser, the signal probe, and how tools/publish_release.py retries
#                    and checks the tag (cc, python3 with cryptography)
#   make test-workers
#                    the Rust workers built for this PC, each against a simulated gateway (Linux, cargo, python3)
#   make assets      the screens' XML and image archives (python3 with Pillow)
#   bash toolchain/tc.sh make arm
#                    the ARM plugins and their test programs, in the build image against the copy of the car
#   bash toolchain/qemu.sh python3 tests/run_arm.py
#                    the ARM checks: each plugin loaded with the car's own HMI libraries under QEMU, and its
#                    vtable compared slot by slot with the car's bmw::PluginApp
#   make rust        the six workers (ena-gateway, engine-codes, boostdeck-collector, shift-deck, bm3-maps and
#                    mhd-maps) for the head unit, static, in build/rust, with test-bm3. python3 tests/run_rust.py
#                    checks them under QEMU, and tools/package_release.py packages them
#   make clean       every build output

CC ?= cc
CXX ?= g++
PYTHON ?= python3
SHELLCHECK ?= shellcheck
CFLAGS ?= -O2 -std=c99 -Wall -Wextra -Werror
CORE = src/gauge_core.c
HEADERS = src/gauge_core.h
.PHONY: assets check syntax lint generated test test-workers arm rust clean

assets:
	$(PYTHON) tools/make_bars.py
	$(PYTHON) tools/make_drive_apps.py

# Every check outside rust/ that needs no copy of the car's system. CI (.github/workflows/ci.yml) runs each as its own
# job, and the Rust unit tests and Clippy as one more.
check: test syntax lint generated

# The apps' C++ on the PC, for errors only: the ARM build needs the car's libraries.
syntax:
	for f in src/*.cpp; do $(CXX) -std=gnu++98 -Wall -Wextra -Werror -fsyntax-only -Isrc -Isdk "$$f" || exit 1; done

lint:
	$(SHELLCHECK) -s sh -S style install/setup.sh
	$(SHELLCHECK) -S style toolchain/tc.sh toolchain/qemu.sh

# The committed screens and headers are what the generators make now.
generated: assets
	git diff --exit-code -- plugin/*.xml plugin/*.manifest src/dial_scales.h src/shift_assets.h

# ---- host ------------------------------------------------------------------------------------------------------------
build:
	mkdir -p build

build/test-core: tests/native/test_core.c $(CORE) $(HEADERS) | build
	$(CC) $(CFLAGS) -Isrc $(filter %.c,$^) -lm -o $@

test: build/test-core
	./build/test-core
	$(PYTHON) -B tests/test_probe_signals.py
	$(PYTHON) -B tests/test_publish_release.py

# ---- ARM (run through toolchain/tc.sh) --------------------------------------------------------------------------------
ARM_CC  = arm-linux-gnueabihf-gcc
ARM_CXX = arm-linux-gnueabihf-g++
SYSROOT ?= /sysroot
ARCH = -march=armv7-a -mfpu=neon -mfloat-abi=hard
ARM_CFLAGS = -O2 -std=c99 -Wall -Wextra -Werror $(ARCH)
# The plugins: C++98 like the NBT Evo originals, no exceptions, hidden symbols except pluginAppInfo.
ARM_CXXFLAGS = -O2 -std=gnu++98 -Wall -Wextra -Werror $(ARCH) -fPIC -fno-exceptions -fno-strict-aliasing \
               -fvisibility=hidden -fvisibility-inlines-hidden
LIBDIRS = -L$(SYSROOT)/usr/lib -L$(SYSROOT)/lib -Wl,-rpath-link,$(SYSROOT)/usr/lib:$(SYSROOT)/lib
HMI_LIBS = -L$(SYSROOT)/opt/hmi/lib -Wl,-rpath-link,$(SYSROOT)/opt/hmi/lib -l:libAppFramework.A.so -l:libCoreFramework.A.so
PLUGIN_LINK = -shared -Wl,--allow-shlib-undefined -Wl,-z,defs $(LIBDIRS) $(HMI_LIBS) -lrt

build-arm/core.o: $(CORE) $(HEADERS) | build-arm
	$(ARM_CC) $(ARM_CFLAGS) -fPIC -fvisibility=hidden -Isrc -c $(CORE) -o $@

build-arm:
	mkdir -p build-arm

build-arm/libBoostDeck.so: src/boost_deck.cpp build-arm/core.o src/*.h sdk/bmw_list.h | build-arm
	$(ARM_CXX) $(ARM_CXXFLAGS) -Isrc -Isdk src/boost_deck.cpp build-arm/core.o -o $@ -Wl,-soname,libBoostDeck.so \
	    $(PLUGIN_LINK) -lm
build-arm/libShiftDeck.so: src/shift_deck.cpp build-arm/core.o src/*.h sdk/bmw_list.h | build-arm
	$(ARM_CXX) $(ARM_CXXFLAGS) -Isrc -Isdk src/shift_deck.cpp build-arm/core.o -o $@ -Wl,-soname,libShiftDeck.so \
	    $(PLUGIN_LINK) -lm
build-arm/libBm3Maps.so: src/bm3_maps.cpp src/*.h sdk/bmw_list.h | build-arm
	$(ARM_CXX) $(ARM_CXXFLAGS) -Isrc -Isdk src/bm3_maps.cpp -o $@ -Wl,-soname,libBm3Maps.so $(PLUGIN_LINK)
build-arm/libMhdMaps.so: src/mhd_maps.cpp src/*.h sdk/bmw_list.h | build-arm
	$(ARM_CXX) $(ARM_CXXFLAGS) -Isrc -Isdk src/mhd_maps.cpp -o $@ -Wl,-soname,libMhdMaps.so $(PLUGIN_LINK)
build-arm/libEngineCodes.so: src/engine_codes.cpp src/*.h sdk/bmw_list.h | build-arm
	$(ARM_CXX) $(ARM_CXXFLAGS) -Isrc -Isdk src/engine_codes.cpp -o $@ -Wl,-soname,libEngineCodes.so $(PLUGIN_LINK)

build-arm/test-plugin-load: tests/native/test_plugin_load.cpp | build-arm
	$(ARM_CXX) -O2 -Wall -Wextra -Werror $(ARCH) tests/native/test_plugin_load.cpp -o $@ $(LIBDIRS) -ldl
build-arm/test-spawn: tests/native/test_spawn.cpp src/diagnostic_worker.h src/paths.h | build-arm
	$(ARM_CXX) -O2 -Wall -Wextra -Werror $(ARCH) -Isrc tests/native/test_spawn.cpp -o $@ $(LIBDIRS)

arm: build-arm/libBoostDeck.so build-arm/libShiftDeck.so build-arm/libBm3Maps.so build-arm/libMhdMaps.so \
     build-arm/libEngineCodes.so build-arm/test-plugin-load build-arm/test-spawn

# ---- Rust (rust/, with the toolchain rust/rust-toolchain.toml pins) -----------------------------------------------------
# Static ARMv7 hard-float binaries, linked by Rust's own rust-lld against the target's musl: no cross compiler, and
# nothing from the car's glibc. cargo runs in rust/ so that rustup and cargo find rust-toolchain.toml and
# .cargo/config.toml.
# From WSL on Windows, make rust CARGO=cargo.exe uses the Windows Rust.
CARGO ?= cargo
RUST_TARGET = armv7-unknown-linux-musleabihf
RUST_OUT = rust/target/$(RUST_TARGET)/release
RUST_PROGRAMS = ena-gateway engine-codes boostdeck-collector shift-deck bm3-maps mhd-maps test-bm3
# The worker tests, which run against any build (tests/support/workers.py). test_bm3_worker runs test-bm3 too.
WORKER_TESTS = test_boostdeck_worker test_shiftdeck_worker test_bm3_worker test_mhd_worker test_engine_codes \
               test_gateway_tool

rust: | build
	cd rust && $(CARGO) build --release --locked --target $(RUST_TARGET)
	mkdir -p build/rust
	cp $(addprefix $(RUST_OUT)/,$(RUST_PROGRAMS)) build/rust/

# The same programs built for this PC, in rust/target/release, each worker against a simulated gateway. Linux only, as
# the workers use Linux's system calls. tests/run_rust.py runs these tests on the head unit's build under QEMU.
test-workers:
	cd rust && $(CARGO) build --release --locked
	for t in $(WORKER_TESTS); do ENA_WORKERS=rust=rust/target/release $(PYTHON) -B tests/$$t.py || exit 1; done

clean:
	rm -rf build build-arm rust/target
