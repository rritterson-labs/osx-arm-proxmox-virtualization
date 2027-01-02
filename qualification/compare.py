"""Compare two sets of full-system TCG trials only for identical guest files."""
import json
from pathlib import Path
from statistics import median

from .benchmark import FILES
from .protocol import require
from .run import digest


def samples(path, hashes):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    require([r["trial"] for r in rows] == [1, 2, 3], "trials")
    for row in rows:
        require(row["mode"] == "tcg" and row["hashes"] == hashes, "guest")
        times = row["seconds"]
        for key in ("boot", "build", "test", "round_trip", "work"):
            require(0 < times[key] < 300, "duration")
        times["boot + work"] = times["boot"] + times["work"]
    return [r["seconds"] for r in rows]


if __name__ == "__main__":
    expected = {name: digest(Path(name)) for name in FILES}
    hosts = [samples(Path(name), expected) for name in ("tcg.jsonl", "x86.jsonl")]
    print("| Median seconds | ARM host | x86 host | x86 speed relative to ARM |")
    print("|---|---:|---:|---:|")
    for phase in hosts[0][0]:
        arm, x86 = (median(r[phase] for r in host) for host in hosts)
        print(f"| {phase} | {arm:.4f} | {x86:.4f} | {arm/x86:.2f}× |")
