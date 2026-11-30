"""Each plugin's setup.sh on a pretend EntryNav2 (tests/support/headunit.py), with the archives from
tools/package_release.py.

Run through tests/run_setup.py, which starts the privileged QEMU container this needs.
"""

import hashlib
import os
import socket
import struct
import sys
import tarfile
import threading
import unittest
from pathlib import Path

from support.headunit import Unit

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "VERSION").read_text().strip()
# The archives to test: dist, as tools/package_release.py writes them, or another folder (ENA_DIST, relative to the
# repository), such as dist/dev.
DIST = ROOT / os.environ.get("ENA_DIST", "dist")
PLUGINS = {"boostdeck": "BoostDeck", "shiftdeck": "ShiftDeck", "bm3-maps": "Bm3Maps", "mhd-maps": "MhdMaps",
           "engine-codes": "EngineCodes"}
WORKERS = {"boostdeck": "boostdeck-collector", "shiftdeck": "shift-deck", "bm3-maps": "bm3-maps",
           "mhd-maps": "mhd-maps", "engine-codes": "engine-codes"}
MARK = ".installed-by-entrynav-apps"
RULE_HSFZ = "OUTPUT -o vbr0 -p tcp --dport 6801 -j ACCEPT"
RULE_HSFZ_OLD = "OUTPUT -d 169.254.0.0/16 -p tcp --dport 6801 -j ACCEPT"  # 0.1.0-test.1
RULES = [RULE_HSFZ, "OUTPUT -o vbr0 -p udp --dport 6811 -j ACCEPT", "INPUT -i vbr0 -p udp --sport 6811 -j ACCEPT"]
GATEWAY = "169.254.10.3"
DATA = "var/local/data/EntryNavApps"


def archive(plugin):
    return DIST / f"{plugin}-{VERSION}-armhf.tar"


def arm_program(*instructions):
    """A static 32-bit ARM EABI 5 hard-float program made of these instructions alone: an ELF header and one segment,
    as setup.sh check sees a Rust worker."""
    code = b"".join(struct.pack("<I", instruction) for instruction in instructions)
    size = 52 + 32 + len(code)
    header = struct.pack("<16sHHIIIIIHHHHHH", b"\x7fELF\x01\x01\x01".ljust(16, b"\0"), 2, 40, 1, 0x10000 + 84, 52, 0,
                         0x05000400, 52, 32, 1, 0, 0, 0)
    return header + struct.pack("<8I", 1, 0, 0x10000, 0x10000, size, size, 5, 0x1000) + code


def exits(code):
    return (0xE3A00000 | code, 0xE3A07001, 0xEF000000)  # mov r0, #code; mov r7, #1 (exit); svc #0


UNDEFINED = (0xE7F000F0,)  # udf: SIGILL
FOREVER = (0xEAFFFFFE,)  # b .


def setup(plugin):
    """The setup.sh of the unpacked archive."""
    return f"sh /tmp/{plugin}-{VERSION}/setup.sh"


def installed(plugin):
    return f"sh /opt/hmi/data/ro/Plugins/{PLUGINS[plugin]}/setup.sh"


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.unit = Unit()
        for plugin in PLUGINS:
            with tarfile.open(archive(plugin)) as tar:
                tar.extractall(self.unit.path("tmp"))

    def tearDown(self):
        self.unit.close()

    def sh(self, script, code=0):
        result = self.unit.sh(script)
        out = result.stdout + result.stderr
        if code is not None:
            self.assertEqual(result.returncode, code, out)
        self.assertTrue(self.unit.root_read_only(), "the system partition was left writable\n" + out)
        return out

    def install(self, plugin):
        out = self.sh(f"{setup(plugin)} install")
        self.assertIn(f"is installed", out)
        return out

    def app_dir(self, plugin):
        return self.unit.path(f"opt/hmi/data/ro/Plugins/{PLUGINS[plugin]}")

    def rules_file(self, plugin):
        return self.unit.path(f"etc/firewall/entrynav-{plugin}.rules")

    def assert_installed(self, plugin):
        folder = self.app_dir(plugin)
        self.assertTrue((folder / MARK).is_file(), plugin)
        self.assertTrue((folder / f"lib{PLUGINS[plugin]}.so").is_file(), plugin)
        self.assertTrue((folder / "setup.sh").is_file(), plugin)
        self.assertTrue(self.rules_file(plugin).read_text().startswith("# EntryNav-Apps "), plugin)

    def assert_absent(self, plugin):
        self.assertFalse(self.app_dir(plugin).exists(), plugin)
        self.assertFalse(self.rules_file(plugin).exists(), plugin)

    def leftovers(self):
        return sorted(p.name for p in self.unit.path("opt").iterdir() if p.name.startswith(".entrynav-"))

    # ---- check ---------------------------------------------------------------------------------------------------
    def release_file(self, plugin, name):
        return self.unit.path(f"tmp/{plugin}-{VERSION}/opt/hmi/data/ro/Plugins/{PLUGINS[plugin]}/{name}")

    def replace_in_release(self, plugin, name, data):
        """data in place of the app folder's file name in plugin's unpacked release, with MD5SUMS to match, as a
        release built that way would have them."""
        relative = f"opt/hmi/data/ro/Plugins/{PLUGINS[plugin]}/{name}"
        path = self.unit.path(f"tmp/{plugin}-{VERSION}/{relative}")
        path.write_bytes(data)
        path.chmod(0o755)
        sums = self.unit.path(f"tmp/{plugin}-{VERSION}/MD5SUMS")
        sums.write_text("".join(f"{hashlib.md5(data).hexdigest()}  {relative}\n" if line.endswith(f"  {relative}")
                                else line + "\n" for line in sums.read_text().splitlines()))

    def test_each_check_passes_and_writes_nothing(self):
        for plugin in PLUGINS:
            with self.subTest(plugin=plugin):
                out = self.sh(f"{setup(plugin)} check")
                self.assertIn("Every check passed", out)
                self.assertIn("every library and function the app uses exists on this car", out)
                # The workers are static: check runs them instead of tracing them (glibc 2.15's loader crashes
                # tracing a static program and then names nothing missing).
                for name in (WORKERS[plugin], "ena-gateway"):
                    self.assertIn(f"info  {name} is statically linked: it needs no library on this car, and it runs "
                                  "here", out)
        self.assertEqual(list(self.unit.path("opt/hmi/data/ro/Plugins").iterdir()), [])
        self.assertEqual(sorted(p.name for p in self.unit.path("etc/firewall").iterdir()),
                         ["HDRadio.rules", "sshd.rules", "whitelist.rules"])
        self.assertEqual(self.unit.rules(), [])

    def test_a_static_program_that_does_not_run_stops_the_install(self):
        """Each of these passed the loader's trace before, which crashed on it and printed nothing missing."""
        for program, why in ((exits(0), "(exit 0)"), (exits(1), "(exit 1)"), (UNDEFINED, "(exit 132)"),
                             (FOREVER, "(still running after 5 seconds)")):
            with self.subTest(why=why):
                self.replace_in_release("mhd-maps", "mhd-maps", arm_program(*program))
                out = self.sh(f"{setup('mhd-maps')} install", 1)
                self.assertIn(f"STOP  mhd-maps is statically linked but doesn't run on this car {why}", out)
                self.assertIn("Not installed: 1 check(s) failed.", out)
                self.assert_absent("mhd-maps")
        self.replace_in_release("mhd-maps", "mhd-maps", arm_program(*exits(2)))
        self.assertIn("info  mhd-maps is statically linked", self.sh(f"{setup('mhd-maps')} check"))

    def test_a_program_for_another_computer_stops_the_install(self):
        static_soft_float = bytearray(arm_program(*exits(2)))
        static_soft_float[36:40] = struct.pack("<I", 0x04000000)  # EABI 4: not the car's
        for data in (Path("/bin/true").read_bytes(), bytes(static_soft_float), b"#!/bin/sh\nexit 2\n"):
            with self.subTest(start=data[:8]):
                self.replace_in_release("engine-codes", "engine-codes", data)
                out = self.sh(f"{setup('engine-codes')} install", 1)
                self.assertIn("STOP  engine-codes is not a program for this head unit's 32-bit ARM Linux", out)
                self.assert_absent("engine-codes")

    def test_check_stops_on_a_writable_system(self):
        self.unit.writable()
        result = self.unit.sh(f"{setup('boostdeck')} check")
        self.unit.read_only()
        self.assertEqual(result.returncode, 1)
        self.assertIn("the system partition is writable right now", result.stdout)

    def another_framework(self):
        """Another build of iDrive's app framework: the car's own library with a byte more, which still loads."""
        path = self.unit.path("opt/hmi/lib/libAppFramework.A.so")
        self.unit.put("opt/hmi/lib/libAppFramework.A.so", path.read_bytes() + b"\0")

    def test_another_app_framework_warns_and_installs(self):
        self.another_framework()
        out = self.sh(f"{setup('shiftdeck')} check")
        self.assertIn("warn  iDrive's app framework differs", out)
        self.assertIn("Every check passed", out)
        self.install("shiftdeck")
        self.assert_installed("shiftdeck")
        self.assertIn("app framework: as checked", self.sh(f"{installed('shiftdeck')} status"))

    def test_status_reports_a_framework_changed_since_the_install(self):
        self.install("shiftdeck")
        self.another_framework()
        self.assertIn("app framework: changed since the installation", self.sh(f"{installed('shiftdeck')} status"))

    def test_install_stops_on_a_damaged_release(self):
        path = self.unit.path(f"tmp/bm3-maps-{VERSION}/opt/hmi/data/ro/Plugins/Bm3Maps/bm3-maps")
        path.write_bytes(path.read_bytes() + b"x")
        self.assertIn("the release is damaged", self.sh(f"{setup('bm3-maps')} install", 1))
        self.assert_absent("bm3-maps")

    def test_folders_not_ours_are_left_alone(self):
        self.unit.put("opt/hmi/data/ro/Plugins/BoostDeck/libBoostDeck.so", b"someone else's")
        self.assertIn("was not installed by EntryNav-Apps: it is left alone", self.sh(f"{setup('boostdeck')} install", 1))
        self.assertEqual(self.unit.path("opt/hmi/data/ro/Plugins/BoostDeck/libBoostDeck.so").read_bytes(),
                         b"someone else's")
        self.assertFalse(self.rules_file("boostdeck").exists())

    def test_firewall_rules_not_ours_are_left_alone(self):
        self.unit.put("etc/firewall/entrynav-shiftdeck.rules", "# something else\n")
        out = self.sh(f"{setup('shiftdeck')} check", 1)
        self.assertIn("/etc/firewall/entrynav-shiftdeck.rules exists and was not installed", out)

    def test_update_takes_over_the_rule_from_before_the_rename(self):
        """BM3 Maps became Bootmod3 Suite: the rule file 0.1.0 installed still names BM3 Maps on its first line."""
        self.install("bm3-maps")
        rules = self.unit.path("etc/firewall/entrynav-bm3-maps.rules")
        old_mark = "# EntryNav-Apps BM3 Maps: lets it reach the car's diagnostic gateway."
        self.unit.put("etc/firewall/entrynav-bm3-maps.rules", old_mark + "\n" + rules.read_text().split("\n", 1)[1])
        self.sh(f"{setup('bm3-maps')} check")
        self.install("bm3-maps")
        self.assertEqual(rules.read_text().split("\n")[0],
                         "# EntryNav-Apps Bootmod3 Suite: lets it reach the car's diagnostic gateway.")

    # ---- one plugin at a time ------------------------------------------------------------------------------------
    def test_install_one_and_its_status(self):
        out = self.install("shiftdeck")
        self.assert_installed("shiftdeck")
        self.assert_absent("boostdeck")
        self.assert_absent("bm3-maps")
        self.assertEqual(self.leftovers(), [])
        self.assertIn("No gateway answered", out)  # nothing answers in the container
        self.assertEqual(self.unit.rules(), RULES)  # the search's rules stay, for the apps' own searches
        status = self.sh(f"{installed('shiftdeck')} status")
        for line in (f"installed: {VERSION}", "files: intact", "firewall rule: installed", "app framework: as checked",
                     "gateway: none"):
            self.assertIn(line, status)
        self.assertIn("installed: no", self.sh(f"{setup('boostdeck')} status"))

    def test_status_reports_damaged_files(self):
        self.install("shiftdeck")
        self.unit.put("opt/hmi/data/ro/Plugins/ShiftDeck/ShiftDeck.xml", "<broken/>")
        self.assertIn("files: damaged", self.sh(f"{installed('shiftdeck')} status"))

    def test_removing_one_keeps_the_others_and_the_shared_gateway(self):
        for plugin in PLUGINS:
            self.install(plugin)
            self.assert_installed(plugin)
        self.unit.path(f"{DATA}/gateway-ip.txt").write_text(GATEWAY + "\n")
        self.unit.path(f"{DATA}/bm3-marker-address").write_text("807FFE50\n")
        self.sh(f"{installed('bm3-maps')} uninstall --purge")
        self.assert_absent("bm3-maps")
        self.assert_installed("boostdeck")
        self.assert_installed("shiftdeck")
        self.assertFalse(self.unit.path(f"{DATA}/bm3-marker-address").exists())  # its own setting goes
        self.assertTrue(self.unit.path(f"{DATA}/gateway-ip.txt").exists())  # the shared one stays
        self.assertEqual(self.unit.rules(), RULES)  # the others still need them
        self.sh(f"{installed('boostdeck')} uninstall")
        self.assertEqual(self.unit.rules(), RULES)
        self.sh(f"{installed('engine-codes')} uninstall")
        self.sh(f"{installed('mhd-maps')} uninstall")
        self.sh(f"{installed('shiftdeck')} uninstall --purge")  # the last one
        for plugin in PLUGINS:
            self.assert_absent(plugin)
        self.assertEqual(self.unit.rules(), [])
        self.assertFalse(self.unit.path(DATA).exists())
        self.assertEqual(self.leftovers(), [])

    def test_update_while_idrive_uses_the_app(self):
        self.install("boostdeck")
        self.unit.hold("/opt/hmi/data/ro/Plugins/BoostDeck/libBoostDeck.so")
        out = self.install("boostdeck")
        self.assertIn("The previous version stays until the restart", out)
        self.assertEqual(self.leftovers(), [".entrynav-boostdeck.old"])
        self.assert_installed("boostdeck")
        self.assertIn("(in use until the restart)", self.sh(f"{installed('boostdeck')} status"))
        self.assertIn("Still in use", self.sh(f"{installed('boostdeck')} tidy", 1))
        self.unit.release()
        self.assertIn("Tidied.", self.sh(f"{installed('boostdeck')} tidy"))
        self.assertEqual(self.leftovers(), [])

    def test_an_interrupted_copy_is_cleaned_up(self):
        self.unit.put(f"opt/.entrynav-shiftdeck.new/{MARK}", "")
        self.assertIn("left by an earlier operation, will be deleted", self.install("shiftdeck"))
        self.assertEqual(self.leftovers(), [])

    def test_uninstall_while_idrive_uses_the_app(self):
        self.install("bm3-maps")
        self.unit.hold("/opt/hmi/data/ro/Plugins/Bm3Maps/libBm3Maps.so")
        self.assertIn("keeps using its files until the restart", self.sh(f"{installed('bm3-maps')} uninstall"))
        self.assert_absent("bm3-maps")
        self.assertEqual(self.leftovers(), [".entrynav-bm3-maps.old"])
        self.unit.release()
        self.assertIn("Tidied.", self.sh(f"sh /{DATA}/bm3-maps-setup.sh tidy"))
        self.assertEqual(self.leftovers(), [])
        self.assertFalse(self.unit.path(f"{DATA}/bm3-maps-setup.sh").exists())

    # ---- the gateway ---------------------------------------------------------------------------------------------
    def test_gateway_is_checked_and_saved(self):
        self.install("boostdeck")
        self.assertEqual(self.unit.sh(f"ifconfig lo:1 {GATEWAY} netmask 255.255.255.255 up").returncode, 0)
        requests = []

        def gateway(listener):
            conn, _ = listener.accept()
            with conn:
                size, _control = struct.unpack(">IH", conn.recv(6, socket.MSG_WAITALL))
                requests.append(conn.recv(size, socket.MSG_WAITALL))
                body = bytes.fromhex("12f44100be3fa813")
                conn.sendall(struct.pack(">IH", len(body), 1) + body)

        with socket.socket() as listener:
            listener.bind((GATEWAY, 6801))
            listener.listen()
            listener.settimeout(20)
            thread = threading.Thread(target=gateway, args=(listener,), daemon=True)
            thread.start()
            out = self.sh(f"{installed('boostdeck')} gateway {GATEWAY}")
            thread.join(5)
        self.assertIn("Saved for the apps", out)
        self.assertEqual(requests, [bytes.fromhex("f4120100")])
        self.assertEqual(self.unit.path(f"{DATA}/gateway-ip.txt").read_text(), GATEWAY + "\n")
        self.assertIn(f"gateway: {GATEWAY}", self.sh(f"{installed('boostdeck')} status"))

    def test_gateway_refuses_an_address_off_the_diagnostic_link(self):
        self.install("boostdeck")
        for address in ("160.48.199.97", "8.8.8.8", "172.32.0.1", "169.254.300.1", "169.254.0.5", "10.1.2", "10.01.2.3"):
            self.assertIn("can't be the gateway", self.sh(f"{installed('boostdeck')} gateway {address}", 1))

    def test_gateway_takes_an_address_from_a_laptops_dhcp_network(self):
        self.install("boostdeck")
        for address in ("10.126.134.54", "172.16.0.9", "192.168.2.3"):
            out = self.sh(f"{installed('boostdeck')} gateway {address}", 1)  # nothing answers in the container
            self.assertNotIn("can't be the gateway", out)
            self.assertIn(f"No connection to {address}", out)

    def test_install_replaces_the_rule_of_0_1_0_test_1(self):
        self.unit.sh(f"iptables -A {RULE_HSFZ_OLD}")
        self.install("shiftdeck")
        self.assertEqual(self.unit.rules(), RULES)

    # ---- stability and hygiene regressions (fixes A to K) --------------------------------------------------------
    def wrap_command(self, name: str, script: str):
        """Replaces a command inside the pretend head unit with a wrapper, saving the original as <path>.real."""
        path = name if name.startswith("/") else self.unit.sh(f"command -v {name}").stdout.strip()
        self.assertTrue(path.startswith("/"), f"could not locate {name!r}")
        real = f"{path}.real"
        self.unit.writable()
        try:
            src = self.unit.path(path)
            dst = self.unit.path(real)
            if not os.path.lexists(dst):
                src.rename(dst)
            elif os.path.lexists(src):
                src.unlink()
            link = os.readlink(dst) if os.path.islink(dst) else ""
            real_exec = f"{link} {os.path.basename(path)}" if "busybox" in link else real
            src.write_text(script.replace("@REAL@", real_exec))
            src.chmod(0o755)
        finally:
            self.unit.read_only()
        return path

    def unwrap_command(self, path: str):
        real = f"{path}.real"
        self.unit.writable()
        try:
            dst = self.unit.path(real)
            if os.path.lexists(dst):
                src = self.unit.path(path)
                if os.path.lexists(src):
                    src.unlink()
                dst.rename(src)
        finally:
            self.unit.read_only()

    def test_overlapping_runs_are_stopped_by_the_shared_lock(self):
        self.install("boostdeck")
        holder = self.unit.hold("/etc/version")
        lock = self.unit.path("tmp/entrynav-apps-setup.lock")
        lock.mkdir()
        (lock / f"owner.{holder.pid}").write_text("")
        try:
            for cmd in (f"{setup('shiftdeck')} install", f"{installed('boostdeck')} uninstall",
                        f"{installed('boostdeck')} tidy"):
                out = self.sh(cmd, 1)
                self.assertIn("STOP  another EntryNav-Apps install, removal or tidy is already running", out)
            self.assertTrue((lock / f"owner.{holder.pid}").exists(), "live lock must not be removed by another run")
        finally:
            self.unit.release()
        # Once the holder is gone, the stale owner marker is reclaimed and cleared automatically.
        self.install("shiftdeck")
        self.assert_installed("shiftdeck")
        self.assertFalse(lock.exists())

    def test_dropped_stdout_after_write_still_finishes_post_write_steps(self):
        # Simulate an SSH disconnect closing stdout right after the remount-ro line (SIGPIPE on next print).
        cut = (
            'while IFS= read -r line; do printf "%s\\n" "$line"; '
            'case $line in *"System partition back to read-only."*) break ;; esac; done'
        )
        out = self.sh(f"{setup('shiftdeck')} install | {cut}", code=None)
        self.assertIn("System partition back to read-only.", out)
        self.assert_installed("shiftdeck")
        self.assertEqual(self.unit.rules(), RULES)

        # Uninstall --purge prints "Settings deleted." before copying KEPT_COPY, so SIGPIPE fires beforehand.
        self.unit.hold("/opt/hmi/data/ro/Plugins/ShiftDeck/libShiftDeck.so")
        self.sh(f"{installed('shiftdeck')} uninstall --purge | {cut}", code=None)
        self.assert_absent("shiftdeck")
        self.assertTrue(self.unit.path(f"{DATA}/shiftdeck-setup.sh").is_file())
        self.unit.release()
        self.sh(f"sh /{DATA}/shiftdeck-setup.sh tidy")

        # Explicit SIGHUP sent right after remount-ro must not kill post-write add_rules.
        self.unit.path("run/iptables-rules").unlink(missing_ok=True)
        hup_script = (
            f"{setup('boostdeck')} install >/tmp/hup-out 2>&1 & pid=$!; "
            "n=0; while [ $n -lt 100 ]; do "
            "  grep -q 'System partition back to read-only.' /tmp/hup-out 2>/dev/null && break; "
            "  usleep 50000; n=$((n + 1)); "
            "done; "
            "kill -HUP $pid 2>/dev/null; wait $pid"
        )
        self.sh(hup_script)
        self.assert_installed("boostdeck")
        self.assertEqual(self.unit.rules(), RULES)

    def test_remount_back_to_read_only_retries_and_warns_when_stuck(self):
        # Fail the first 2 remount,ro attempts, succeed on the 3rd.
        mount_path = self.wrap_command("mount", """#!/bin/sh
case " $* " in
    *" remount,ro "*)
        n=$(cat /tmp/ro-tries 2>/dev/null || echo 0)
        n=$((n + 1))
        echo "$n" >/tmp/ro-tries
        [ "$n" -ge 3 ] || exit 1
        ;;
esac
exec @REAL@ "$@"
""")
        try:
            out = self.install("shiftdeck")
            self.assertIn("System partition back to read-only.", out)
            self.assertEqual(self.unit.path("tmp/ro-tries").read_text().strip(), "3")
        finally:
            self.unwrap_command(mount_path)

        # Always fail remount,ro AND live iptables: remount must try 10 times, exit 1, and keep WARNING: reserved
        # for the remount failure (not shadowed by a second WARNING from add_rules).
        mount_path = self.wrap_command("mount", """#!/bin/sh
case " $* " in
    *" remount,ro "*)
        n=$(cat /tmp/ro-fail-tries 2>/dev/null || echo 0)
        n=$((n + 1))
        echo "$n" >/tmp/ro-fail-tries
        exit 1
        ;;
esac
exec @REAL@ "$@"
""")
        iptables_path = self.wrap_command("iptables", "#!/bin/sh\nexit 1\n")
        try:
            result = self.unit.sh(f"{setup('boostdeck')} install")
            out = result.stdout + result.stderr
            self.assertEqual(result.returncode, 1, out)
            self.assertEqual(self.unit.path("tmp/ro-fail-tries").read_text().strip(), "10")
            warnings = [line for line in out.splitlines() if line.startswith("WARNING")]
            self.assertEqual(len(warnings), 1, out)
            self.assertIn("system partition is still writable", warnings[0])
            self.assertEqual(out.count("could not add the live firewall rules"), 1, out)
        finally:
            self.unwrap_command(iptables_path)
            self.unwrap_command(mount_path)
            self.unit.read_only()

    def test_failed_rule_write_leaves_previous_install_intact_and_cleans_temp_rule(self):
        # First test a failed fresh install: rules fail before swap_in and .rules.new is cleaned up.
        cp_path = self.wrap_command("cp", """#!/bin/sh
for a in "$@"; do
    case $a in
        *.rules.new)
            printf 'corrupt partial file\\n' >"$a"
            exit 1
            ;;
    esac
done
exec @REAL@ "$@"
""")
        try:
            out = self.sh(f"{setup('boostdeck')} install", 1)
            self.assertIn("Install failed: the firewall rule could not be installed", out)
            self.assert_absent("boostdeck")
            self.assertFalse(self.unit.path("etc/firewall/.entrynav-boostdeck.rules.new").exists())
            self.assertEqual(self.leftovers(), [])
        finally:
            self.unwrap_command(cp_path)

        # Install cleanly, then verify a failed rule write during an update leaves the existing install and rules intact.
        self.install("boostdeck")
        self.assert_installed("boostdeck")
        old_rules = self.rules_file("boostdeck").read_text()
        cp_path = self.wrap_command("cp", """#!/bin/sh
for a in "$@"; do
    case $a in
        *.rules.new)
            printf 'corrupt partial file\\n' >"$a"
            exit 1
            ;;
    esac
done
exec @REAL@ "$@"
""")
        try:
            out = self.sh(f"{setup('boostdeck')} install", 1)
            self.assertIn("Install failed: the firewall rule could not be installed", out)
            self.assert_installed("boostdeck")
            self.assertEqual(self.rules_file("boostdeck").read_text(), old_rules)
            self.assertFalse(self.unit.path("etc/firewall/.entrynav-boostdeck.rules.new").exists())
        finally:
            self.unwrap_command(cp_path)

        # If swap_in fails on a fresh install after install_rules succeeded, the newly created rules file is removed.
        mv_path = self.wrap_command("mv", """#!/bin/sh
case " $* " in
    *"/opt/.entrynav-shiftdeck.new /opt/hmi/data/ro/Plugins/ShiftDeck"*) exit 1 ;;
esac
exec @REAL@ "$@"
""")
        try:
            out = self.sh(f"{setup('shiftdeck')} install", 1)
            self.assertIn("Install failed: the new version could not be moved in place", out)
            self.assert_absent("shiftdeck")
            self.assertEqual(self.leftovers(), [])
        finally:
            self.unwrap_command(mv_path)

    def test_failed_uninstall_move_keeps_firewall_rule(self):
        self.install("shiftdeck")
        mv_path = self.wrap_command("mv", """#!/bin/sh
case " $* " in
    *"/opt/hmi/data/ro/Plugins/ShiftDeck /opt/.entrynav-shiftdeck.old"*) exit 1 ;;
esac
exec @REAL@ "$@"
""")
        try:
            out = self.sh(f"{installed('shiftdeck')} uninstall", 1)
            self.assertIn("Not everything could be removed", out)
            # App is still installed, so its firewall rule must still be present.
            self.assert_installed("shiftdeck")
        finally:
            self.unwrap_command(mv_path)

    def test_purging_the_last_app_keeps_another_apps_tidy_script_and_settings(self):
        self.install("boostdeck")
        self.install("shiftdeck")
        self.unit.path(f"{DATA}/gateway-ip.txt").write_text(GATEWAY + "\n")
        self.unit.path(f"{DATA}/boostdeck-temperature").write_text("C\n")
        self.unit.path(f"{DATA}/shiftdeck-speed").write_text("MPH\n")

        # Remove boostdeck while iDrive holds it open, keeping its tidy script and setting.
        self.unit.hold("/opt/hmi/data/ro/Plugins/BoostDeck/libBoostDeck.so")
        self.sh(f"{installed('boostdeck')} uninstall")
        self.assertTrue(self.unit.path(f"{DATA}/boostdeck-setup.sh").is_file())

        # Purge the last remaining installed app (shiftdeck).
        self.sh(f"{installed('shiftdeck')} uninstall --purge")
        self.assertFalse(self.unit.path(f"{DATA}/shiftdeck-speed").exists())
        self.assertFalse(self.unit.path(f"{DATA}/gateway-ip.txt").exists())
        # BoostDeck's tidy script and setting must still be intact.
        self.assertTrue(self.unit.path(f"{DATA}/boostdeck-setup.sh").is_file())
        self.assertTrue(self.unit.path(f"{DATA}/boostdeck-temperature").is_file())

        # After reboot (release), boostdeck's kept tidy script still cleans up its .old folder.
        self.unit.release()
        self.assertIn("Tidied.", self.sh(f"sh /{DATA}/boostdeck-setup.sh tidy"))
        self.assertEqual(self.leftovers(), [])
        self.assertFalse(self.unit.path(f"{DATA}/boostdeck-setup.sh").exists())
        self.assertTrue(self.unit.path(f"{DATA}/boostdeck-temperature").is_file())

    def test_tidy_checks_basics_and_does_not_remount_when_still_in_use(self):
        self.install("boostdeck")
        self.unit.hold("/opt/hmi/data/ro/Plugins/BoostDeck/libBoostDeck.so")
        self.install("boostdeck")

        # Non-root check must stop tidy immediately before checking leftovers or remounting.
        id_path = self.wrap_command("id", "#!/bin/sh\necho 1000\n")
        try:
            out = self.sh(f"{installed('boostdeck')} tidy", 1)
            self.assertIn("STOP  run as root", out)
            self.assertNotIn("Still in use", out)
        finally:
            self.unwrap_command(id_path)

        # While the only leftover is still in use, tidy must fail without remounting / writable.
        mount_path = self.wrap_command("mount", """#!/bin/sh
echo "$*" >>/tmp/mount-calls
exec @REAL@ "$@"
""")
        try:
            out = self.sh(f"{installed('boostdeck')} tidy", 1)
            self.assertIn("Still in use", out)
            self.assertFalse(self.unit.path("tmp/mount-calls").exists(), "tidy must not remount / when nothing is removable")
        finally:
            self.unwrap_command(mount_path)

    def test_loader_failure_without_missing_symbol_text_stops_install(self):
        # A valid 32-bit ARM ELF header + PT_DYNAMIC phdr pointing past EOF: linking() sees "dynamic", and the car's
        # real loader fails with a non-zero exit code without printing "not found" or "undefined symbol".
        header = struct.pack("<16sHHIIIIIHHHHHH", b"\x7fELF\x01\x01\x01".ljust(16, b"\0"), 3, 40, 1, 0, 52, 0,
                             0x05000400, 52, 32, 1, 0, 0, 0)
        phdr_dynamic = struct.pack("<8I", 2, 0x10000, 0x10000, 0x10000, 64, 64, 6, 4)
        self.replace_in_release("boostdeck", "libBoostDeck.so", header + phdr_dynamic)
        out = self.sh(f"{setup('boostdeck')} check", 1)
        self.assertIn("STOP  libBoostDeck.so: the car's loader failed to check it", out)

    def test_empty_frameworks_and_unreadable_space_do_not_pass(self):
        # Empty frameworks.md5 in a release stops check.
        fw_path = self.unit.path(f"tmp/shiftdeck-{VERSION}/frameworks.md5")
        fw_path.write_text("")
        sums = self.unit.path(f"tmp/shiftdeck-{VERSION}/MD5SUMS")
        empty_md5 = hashlib.md5(b"").hexdigest()
        sums.write_text("".join(f"{empty_md5}  frameworks.md5\n" if line.endswith("  frameworks.md5")
                                else line + "\n" for line in sums.read_text().splitlines()))
        out = self.sh(f"{setup('shiftdeck')} check", 1)
        self.assertIn("frameworks.md5 has no checksums", out)

        # Empty frameworks.md5 on an installed app reports changed, not as checked.
        self.install("boostdeck")
        self.unit.put("opt/hmi/data/ro/Plugins/BoostDeck/frameworks.md5", "")
        self.assertIn("app framework: changed since the installation", self.sh(f"{installed('boostdeck')} status"))

        # Missing du output must fail space check rather than treating need as 0.
        du_path = self.wrap_command("du", "#!/bin/sh\nexit 1\n")
        try:
            out = self.sh(f"{setup('boostdeck')} check", 1)
            self.assertIn("the free space on the system partition could not be read", out)
        finally:
            self.unwrap_command(du_path)

    def test_status_does_not_append_to_setup_log(self):
        self.install("shiftdeck")
        log = self.unit.path("tmp/entrynav-apps-setup.log")
        size_before = log.stat().st_size
        for _ in range(5):
            status = self.sh(f"{installed('shiftdeck')} status")
            self.assertIn("files: intact", status)
        self.assertEqual(log.stat().st_size, size_before)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[1:]], verbosity=2)
