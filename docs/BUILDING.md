# Building, testing and releasing

## Prerequisites

Building the ARM plugins and running the QEMU checks requires Docker and the same images AA-EntryNav uses:

- `entrynav2-tc:4.7` to compile the C++ plugins against the head unit's libraries.
- `aa-entrynav-qemu:local` to load the plugins and run the worker tests under QEMU.
- A copy of the car's system in the `entrynav2-rootfs` Docker volume (`HU_ROOTFS` names another volume or folder). This
  copy holds BMW files and never goes into git.

Building the workers uses the Rust toolchain pinned in `rust/rust-toolchain.toml`. Host tests need Python 3 with
`cryptography`, and regenerating the screen assets needs Python 3 with Pillow.

## Commands

| Command | What it does |
|---|---|
| `make test` | Runs PC tests: the frame parser, the signal probe and the publish script (Linux or WSL, Python with `cryptography`) |
| `make check` | Runs `make test`, C++ syntax checks, ShellCheck and a check that committed screens match their generators |
| `make assets` | Generates the screens' XML, headers and image archives (Python with Pillow) |
| `make rust` | Builds the six static ARM workers and `test-bm3` into `build/rust`. From WSL on Windows: `make rust CARGO=cargo.exe` |
| `make test-workers` | Builds the workers for a Linux PC and tests each against a simulated gateway |
| `cargo test --locked` and `cargo clippy --locked --all-targets -- -D warnings` in `rust/` | Runs worker unit tests and Clippy. Workers use Linux syscalls, so run these in WSL or Docker on Windows |
| `bash toolchain/tc.sh make arm` | Compiles the ARM plugins and their test binaries into `build-arm/` |
| `bash toolchain/qemu.sh python3 tests/run_arm.py` | Loads each plugin with the car's HMI libraries under QEMU and checks its vtable |
| `python3 tests/run_rust.py` | Runs the head unit's Rust workers through their unit, worker and equivalence tests under QEMU |
| `python3 tools/package_release.py` | Builds one release archive per app in `dist/` |
| `python3 tests/run_setup.py` | Tests `setup.sh` and Flare Drive's install scripts against a simulated head unit |
| `python3 tools/check.py` | Runs the ARM build, QEMU checks, host tests, packaging and `setup.sh` tests in release order. Run `make rust` and `make assets` first |

CI (`.github/workflows/ci.yml`) runs the PC checks (`make test`, `make syntax`, `make lint`, `make generated`) and the
Rust unit tests, Clippy and `make test-workers` on every push. CI cannot hold the copy of the car's system, so the ARM
build and QEMU checks run locally through `tools/check.py`, which `tools/publish_release.py` runs before every release.

## Workers and test fixtures

The six workers (`ena-gateway`, `engine-codes`, `boostdeck-collector`, `shift-deck`, `bm3-maps`, `mhd-maps`) live in
`rust/` and share diagnostic code in `ena-diag`. They replaced C workers in November 2026. `tests/fixtures` records the
behaviour expected in each equivalence scenario, and `tests/run_rust.py` checks the Rust workers against it. If a change
alters a recorded scenario on purpose, update that scenario's result in the fixture.

MHD+ Suite's `mhd-maps` worker has matched the recorded scenarios under QEMU, and has not yet run in a car.

## Publishing a release

All five apps share one version in `VERSION`, and every release ships all five together.

`tools/publish_release.py publish` runs `tools/check.py`, sends each archive to Flare Drive's plugin catalog through
`flare-publish` using `catalog/<id>.toml` as its manifest, tags `vX.Y.Z` and creates the GitHub Release from that
version's `CHANGELOG.md` section.

Publishing requires the Flare Drive repo cloned beside this one (or `FLARE_DRIVE_REPO`), the publishing token and the
release signing key (`~/.flare-drive/release-signing-key` or `FLARE_DRIVE_SIGNING_KEY`). The script refuses a dirty or
unpushed tree, or a `CHANGELOG.md` section missing any app's Flare Drive note. If a publish stops part way, running it
again finishes the remaining steps.

See Flare Drive's `docs/publishing.md` for the full publishing process.
