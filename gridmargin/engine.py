"""Untrusted witness construction and offline replay. All published results pass check.verify."""

from copy import deepcopy
from time import monotonic

from . import check


def source():
    return [complex(*z) / 1000 for z in check.SOURCE]


def aggregate(m, values):
    total = list(values)
    for i in reversed(range(len(m["lines"]))):
        p = m["lines"][i]["parent"]
        if p >= 0:
            for j in range(3):
                total[3 * p + j] += total[3 * i + j]
    return total


def forward(m, branches, gain=1):
    v = []
    for i, line in enumerate(m["lines"]):
        p = line["parent"]
        parent = source() if p < 0 else v[3 * p : 3 * p + 3]
        for j, row in enumerate(line["z_mohm"]):
            drop = (
                sum(complex(*z) * a for z, a in zip(row, branches[3 * i : 3 * i + 3]))
                / 1000
            )
            v.append(parent[j] - gain * drop)
    return v


def solve(m, powers, gain=1, start=None):
    v = start or source() * len(m["lines"])
    for _ in range(80):
        current = [(s / u).conjugate() for s, u in zip(powers, v)]
        branch = aggregate(m, current)
        new = forward(m, branch, gain)
        if max(abs(a - b) for a, b in zip(new, v)) < 1e-9:
            return new, current, branch
        v = new
    raise ValueError("AC iteration failed")


def injections(m, label, t, k, mode, x, u):
    s = [complex(p + a * u, q + b * u) for p, q, a, b in m["states"][label]["base"][t]]
    for i, (d, w) in enumerate(zip(m["devices"], check.weights(m, label, mode))):
        s[d["at"]] += (
            k * d["profile"][t] * w / 1000 * x[i if mode == "independent" else 0]
        )
    return s


def point(m, label, t, k, mode, x, u=0, z=0):
    check.validate(m)
    check.integer(k, 0)
    check.require(
        len(x) == (1 if mode == "coordinated" else len(m["devices"]))
        and all(0 <= a <= 1 for a in x)
        and abs(u) <= 1
        and abs(z) <= 1,
        "point domain",
    )
    local = deepcopy(m)
    for line in local["lines"]:
        g = 1 + z * line["tolerance"] / 1000
        line["z_mohm"] = [[[r * g, h * g] for r, h in row] for row in line["z_mohm"]]
    v, _, i = solve(local, injections(m, label, t, k, mode, x, u))
    limits = [a for line in m["lines"] for a in line["amps"]]
    return {
        "volts": list(map(abs, v)),
        "amps": list(map(abs, i)),
        "network_ok": all(m["min_mv"] <= abs(a) * 1000 <= m["max_mv"] for a in v)
        and all(abs(a) <= b for a, b in zip(i, limits)),
    }


def witness(m, label, t, k, mode, method, start=None):
    if method == "convex":
        r = min(999998 - m["min_mv"], m["max_mv"] - 1000002)
        return [[*v, 0, 0, r] for v in check.SOURCE] * len(m["lines"])
    check.require(method == "nonlinear", "method")
    powers = injections(m, label, t, k, mode, [0.5] * len(m["devices"]), 0)
    v, j, _ = solve(m, powers, start=start)
    # Use the full voltage window to majorize the radius recurrence.
    low = m["min_mv"] / 1000
    deviations = []
    for s, poly in zip(powers, check.vertices(m, label, t, k, mode)):
        deviations.append(
            (max(abs(complex(*x) / 1000 - s) for x in poly) + m["error_va"] + 3) / low
        )
    branch = aggregate(m, j)
    radius = [0.0] * len(v)
    for _ in range(30):
        errors = aggregate(
            m, [d + abs(a) * r / low for d, a, r in zip(deviations, j, radius)]
        )
        new = []
        for i, line in enumerate(m["lines"]):
            parent = line["parent"]
            for h, row in enumerate(line["z_mohm"]):
                r = 0 if parent < 0 else new[3 * parent + h]
                for b, z in enumerate(row, 3 * i):
                    r += (
                        (abs(complex(*z)) + 1)
                        / 1000
                        * (
                            errors[b]
                            + line["tolerance"]
                            / 1000
                            * (abs(branch[b]) + errors[b] + 0.002)
                        )
                    )
                new.append(r + 0.006)
        if max(abs(a - b) for a, b in zip(radius, new)) < 1e-5:
            radius = new
            break
        radius = new
    return [
        [
            round(a.real * 1000),
            round(a.imag * 1000),
            round(b.real * 1000),
            round(b.imag * 1000),
            int(r * 1000) + 2,
        ]
        for a, b, r in zip(v, j, radius)
    ]


def same_cell(old, m, label, t):
    # A revision change mandates fresh replay even for identical local physics.
    return (
        all(old[key] == m[key] for key in m if key not in ("epoch", "states"))
        and label in old["states"]
        and old["states"][label]["participation"] == m["states"][label]["participation"]
        and old["states"][label]["base"][t] == m["states"][label]["base"][t]
    )


def certify(
    m,
    k,
    mode="independent",
    method="nonlinear",
    *,
    prior=None,
    strategy="cold",
    stats=None,
    deadline=None,
):
    """deadline is absolute monotonic time. No partial proof can be returned."""

    def tick():
        if deadline is not None and not monotonic() <= deadline:
            raise TimeoutError("expired")

    tick()
    check.validate(m)
    check.devices(m, k, mode)
    check.require(strategy in ("cold", "warm", "basic", "selective"), "strategy")
    count = 0
    cells = {}
    if (
        strategy == "cold"
        or not isinstance(prior, dict)
        or prior.get("mode") != mode
        or prior.get("kw") != k
    ):
        prior = None
    if strategy == "basic" and prior:
        # Reuse numerical witnesses only after complete replay against the new snapshot.
        try:
            candidate = {
                "model": deepcopy(m),
                "kw": k,
                "mode": mode,
                "cells": deepcopy(prior["cells"]),
            }
            check.verify(m, candidate)
        except (ValueError, IndexError, KeyError, TypeError, ArithmeticError):
            prior = None
        else:
            if stats is not None:
                stats.update(
                    reused=sum(map(len, candidate["cells"].values())), rebuilt=0
                )
            tick()
            return candidate
    for label, state in m["states"].items():
        cells[label] = []
        for t in range(len(state["base"])):
            tick()
            start = None
            if prior:
                try:
                    prev = prior["model"]
                    candidate = prior["cells"][label][t]
                    if strategy == "selective" and same_cell(prev, m, label, t):
                        cells[label].append(deepcopy(candidate))
                        count += 1
                        continue
                    if strategy == "warm" and prev["lines"] == m["lines"]:
                        start = [complex(x, y) / 1000 for x, y, *_ in candidate]
                except (ValueError, TypeError, IndexError, KeyError):
                    pass
            cells[label].append(witness(m, label, t, k, mode, method, start))
    proof = {"model": deepcopy(m), "kw": k, "mode": mode, "cells": cells}
    check.verify(m, proof)
    if stats is not None:
        stats.update(reused=count, rebuilt=sum(map(len, cells.values())) - count)
    tick()
    return proof


def capacity(m, upper, mode="independent", method="nonlinear"):
    """Binary search for a lower bound. A rejection is never an infeasibility proof."""
    check.integer(upper, 0)
    best = certify(m, 0, mode, method)
    hi = upper + 1
    while hi > best["kw"] + 1:
        k = (hi + best["kw"]) // 2
        try:
            best = certify(m, k, mode, method)
        except (ArithmeticError, ValueError):
            hi = k
    return best


def release(current, proof, *, fresh):
    """Caller supplies trusted current snapshot and external telemetry freshness."""
    try:
        if fresh is True:
            check.verify(current, proof)
            return {"status": "verified", "kw": proof["kw"], "mode": proof["mode"]}
    except (ValueError, TypeError, LookupError, ArithmeticError, RecursionError):
        return {"status": "withhold", "kw": None}
    return {"status": "withhold", "kw": None}
