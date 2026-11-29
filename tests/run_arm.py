#!/usr/bin/env python3
"""The ARM checks of the apps' libraries, with the car's own libraries under QEMU: each app loads as iDrive loads it,
its vtable matches the car's bmw::PluginApp, and the apps start their workers with the car's glibc. tests/run_rust.py
checks the workers. Run in the QEMU image after the ARM build:

    bash toolchain/tc.sh make arm
    bash toolchain/qemu.sh python3 tests/run_arm.py
"""

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYSROOT = "/sysroot"
QEMU = ["qemu-arm", "-L", SYSROOT, "-E", "LD_LIBRARY_PATH=/opt/hmi/lib:/usr/local/lib:/usr/lib:/lib", "-E",
        "LD_BIND_NOW=1"]
ARM = ROOT / "build-arm"
PLUGINS = [("libBoostDeck.so", "BoostDeck", "_ZTV9BoostDeck"), ("libShiftDeck.so", "ShiftDeck", "_ZTV9ShiftDeck"),
           ("libBm3Maps.so", "Bm3Maps", "_ZTV7Bm3Maps"), ("libMhdMaps.so", "MhdMaps", "_ZTV7MhdMaps"),
           ("libEngineCodes.so", "EngineCodes", "_ZTV11EngineCodes")]


def run(name, command, expect="PASS", code=0):
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    out = result.stdout + result.stderr
    if result.returncode != code or expect not in out:
        raise SystemExit(f"FAIL {name} (exit {result.returncode})\n{out}")
    print(out.strip() if expect == "PASS" else f"PASS {name}", flush=True)


def frameworks_match():
    """install/frameworks.md5, which setup.sh check compares with the car, must name the libraries checked here."""
    for line in (ROOT / "install/frameworks.md5").read_text().splitlines():
        digest, path = line.split("  ")
        actual = hashlib.md5((Path(SYSROOT) / path.lstrip("/")).read_bytes()).hexdigest()
        if actual != digest:
            raise SystemExit(f"FAIL install/frameworks.md5: {path} is {actual} in the copy of the car, not {digest}")
    print("PASS install/frameworks.md5 matches the copy of the car these checks use", flush=True)


def main():
    frameworks_match()
    for lib, name, _ in PLUGINS:
        run(f"load {name}", [*QEMU, str(ARM / "test-plugin-load"), str(ARM / lib), name])
    run("vtables", [sys.executable, str(ROOT / "tests/support/check_vtable.py"), SYSROOT,
                    *[f"{ARM / lib}:{vtable}" for lib, _, vtable in PLUGINS]])
    run("worker spawn", [*QEMU, str(ARM / "test-spawn"), "--hu-glibc"])
    print("PASS all ARM checks")


if __name__ == "__main__":
    main()
