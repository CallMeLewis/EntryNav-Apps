r"""What the equivalence tests (tests/test_worker_equivalence.py, tests/test_gauge_equivalence.py) compare each build
with: what the C workers did in every scenario, recorded under QEMU in tests/fixtures/<worker>.json before the C was
deleted. They keep the Rust workers checked against the C's behaviour. Every build in ENA_WORKERS that has the worker
is compared with them.

    ENA_WORKERS=rust=build/rust ENA_WORKER_RUNNER="qemu-arm -L /sysroot ..." python3 tests/test_worker_equivalence.py
"""

import json
import re
from pathlib import Path

from .workers import builds

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
# Ports picked at random for a run (unused_port), which the workers' lines may print: written as PORT, so that a result
# recorded once still compares.
PORTS = set()


class Recorded:
    """A recorded measurement: what a scenario's Within held, its value. Within.agrees(recorded) reads only that."""

    def __init__(self, value):
        self.value = value

    def __repr__(self):
        return "None" if self.value is None else f"{self.value:.3f}"


def _encode(value):
    if hasattr(value, "agrees"):  # a Within, or a Recorded read back
        return {"within": value.value}
    raise TypeError(f"{type(value).__name__} isn't recordable")


def _decode(item):
    return Recorded(item["within"]) if set(item) == {"within"} else item


def _ports_out(text):
    for port in sorted(PORTS, key=lambda p: -len(str(p))):
        text = re.sub(rf"\b{port}\b", "PORT", text)
    return text


def plain(result):
    """result as JSON has it (tuples as lists, measurements as {"within": value}), with the random ports in stdout and
    stderr written as PORT: what is recorded, and what is compared."""
    data = json.loads(json.dumps(result, default=_encode))
    for key in ("stdout", "stderr"):
        if isinstance(data.get(key), str):
            data[key] = _ports_out(data[key])
    return data


def revived(data):
    """A recorded result with its measurements back as objects that Within.agrees can read."""
    return json.loads(json.dumps(data), object_hook=_decode)


def fixture_path(worker):
    return FIXTURES / f"{worker}.json"


_loaded = {}


def _scenarios(worker):
    if worker not in _loaded:
        path = fixture_path(worker)
        _loaded[worker] = json.loads(path.read_text(encoding="utf-8"))["scenarios"] if path.is_file() else {}
    return _loaded[worker]


def recorded(worker, name):
    """The C's recorded result for scenario name, or None when it has none."""
    data = _scenarios(worker).get(name)
    return None if data is None else revived(data)


def uncovered(worker, scenarios):
    """(scenarios with no recorded result, recorded results with no scenario), each sorted. Both must be empty: a
    scenario with no recording would check nothing."""
    names, kept = set(scenarios), set(_scenarios(worker))
    return sorted(names - kept), sorted(kept - names)


def present(worker):
    """[(label, folder)] of the builds that have worker."""
    return [(label, folder) for label, folder in builds() if (folder / worker).is_file()]
