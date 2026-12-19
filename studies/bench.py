"""Fixed-service renewal experiment. Redirect stdout for the full timing trace."""

import json
import platform
from copy import deepcopy
from random import Random
from statistics import median
from time import perf_counter_ns, process_time_ns

from gridmargin import capacity, certify, point, release, verify
from gridmargin.check import loads, read
from gridmargin.scenarios import compare, solo


def timed(job):
    start = perf_counter_ns()
    cpu = process_time_ns()
    obj = job()
    return obj, (perf_counter_ns() - start) / 1e6, (process_time_ns() - cpu) / 1e6


def renewal(m, n=15):
    k = 24
    before = json.dumps(certify(m, k))
    rng = Random(187)
    rows = []
    for event in ("small_scan", "one_scan", "topology", "repeat"):
        new = deepcopy(m)
        if event != "repeat":
            new["epoch"] = "scan-002"
        if event == "small_scan":
            new["states"]["cloud"]["base"][1][3][0] += 100
        if event == "one_scan":
            new["states"]["cloud"]["base"][1][3][0] += 1400
        if event == "topology":
            new["lines"][1]["parent"] = -1
            new["topology"] = "two laterals"
        data = json.dumps(new)
        assert (release(new, loads(before), fresh=True)["kw"] == k) == (
            event == "repeat"
        )
        for trial in range(n):
            methods = ["cold", "warm", "basic", "selective"]
            rng.shuffle(methods)
            for method in methods:
                stats = {}

                def replay(data=data, method=method, stats=stats):
                    snapshot = loads(data)
                    proof = certify(
                        snapshot,
                        k,
                        prior=loads(before) if method != "cold" else None,
                        strategy=method,
                        stats=stats,
                    )
                    buf = json.dumps(proof)
                    verify(snapshot, loads(buf))
                    return len(buf)

                try:
                    length, ms, cpu = timed(replay)
                    rows.append(
                        dict(
                            event=event,
                            trial=trial,
                            method=method,
                            ms=ms,
                            cpu_ms=cpu,
                            bytes=length,
                            **stats,
                        )
                    )
                except (
                    OSError,
                    ValueError,
                    TypeError,
                    LookupError,
                    ArithmeticError,
                    RecursionError,
                ) as e:
                    rows.append(
                        {
                            "event": event,
                            "trial": trial,
                            "method": method,
                            "failure": str(e),
                        }
                    )
    summary = []
    for event in sorted({r["event"] for r in rows}):
        for method in ["cold", "warm", "basic", "selective"]:
            ok = [
                r
                for r in rows
                if r["event"] == event and r["method"] == method and "failure" not in r
            ]
            if ok:
                summary.append(
                    {
                        "event": event,
                        "method": method,
                        "median_ms": median(r["ms"] for r in ok),
                        "median_cpu_ms": median(r["cpu_ms"] for r in ok),
                        "max_ms": max(r["ms"] for r in ok),
                        "reused": ok[0]["reused"],
                        "failures": n - len(ok),
                    }
                )
            else:
                summary.append(
                    {
                        "event": event,
                        "method": method,
                        "median_ms": None,
                        "median_cpu_ms": None,
                        "max_ms": None,
                        "reused": None,
                        "failures": n,
                    }
                )
    return {"scale_kw": k, "repeats": n, "summary": summary, "trace": rows}


def experiment():
    m = read("examples/harbor.json")
    shifted = deepcopy(m)
    shifted["epoch"] = "heat"
    for s in shifted["states"].values():
        for step in s["base"]:
            for p in step:
                p[0] = p[0] * 6 // 5
    for line in shifted["lines"]:
        line["tolerance"] = 70
    results = []
    for model in (m, shifted):
        for mode in ("independent", "coordinated"):
            for method in ("convex", "nonlinear"):

                def search(model=model, method=method, mode=mode):
                    obj = loads(json.dumps(model))
                    proof = capacity(obj, 120, mode, method)
                    return proof["kw"], verify(obj, loads(json.dumps(proof)))

                (kw, b), ms, cpu = timed(search)
                flat = [row for state in b.values() for step in state for row in step]
                results.append(
                    {
                        "epoch": model["epoch"],
                        "mode": mode,
                        "method": method,
                        "kw": kw,
                        "min_mv": min(row[0] for row in flat),
                        "max_ma": max(row[2] for row in flat),
                        "ms": ms,
                        "cpu_ms": cpu,
                    }
                )
    evidence = []
    for mode, x in [("independent", [0, 1, 1, 1]), ("coordinated", [1])]:
        for k in range(1, 100):
            r = point(m, "cloud", 0, k, mode, x, 1, 1)
            if not r["network_ok"]:
                evidence.append(dict(mode=mode, kw=k, x=x, **r))
                break
    return {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "system": platform.system(),
        "capacity": results,
        "corner_failures": evidence,
        "solo_kw": [capacity(solo(m, i), 120)["kw"] for i in range(len(m["devices"]))],
        "upgrades": list(compare(m)),
        "renewal": renewal(m),
    }


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2))
