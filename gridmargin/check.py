"""Standalone, integer-only proof kernel. Run with Python 3.10+ and no producer."""

import json
import sys
from fractions import Fraction
from itertools import product
from math import isqrt

SOURCE = [[1000000, 0], [-500000, -866025], [-500000, 866025]]  # mV
BILLION = 10**9


def require(ok, why):
    if not ok:
        raise ValueError(why)


def integer(x, low=None, high=None):
    require(
        type(x) is int and (low is None or x >= low) and (high is None or x <= high),
        "integer/range",
    )
    return x


def fields(x, names):
    require(type(x) is dict and set(x) == set(names.split()), "keys: " + names)


def array(x, n=None):
    require(type(x) is list and (n is None or len(x) == n), "array dimension")
    return x


def loads(s):
    def unique(pairs):
        require(len(pairs) == len(dict(pairs)), "duplicate key")
        return dict(pairs)

    return json.loads(s, object_pairs_hook=unique)


def read(path):
    with open(path, encoding="utf8") as f:
        return loads(f.read())


def validate(m):
    fields(
        m, "schema epoch topology min_mv max_mv error_va minutes lines devices states"
    )
    require(m["schema"] == "gm1", "unsupported schema")
    for k in ("epoch", "topology"):
        require(type(m[k]) is str and m[k], "missing revision")
    integer(m["min_mv"], 1, 999999)
    integer(m["max_mv"], 1000000)
    integer(m["error_va"], 0)
    integer(m["minutes"], 1)
    n = 3 * len(array(m["lines"]))
    require(
        n > 0 and array(m["devices"]) and type(m["states"]) is dict and m["states"],
        "empty domain",
    )
    for i, line in enumerate(m["lines"]):
        fields(line, "parent z_mohm tolerance amps")
        integer(line["parent"], -1, i - 1)
        integer(line["tolerance"], 0, 999)
        for a in array(line["amps"], 3):
            integer(a, 1)
        for row in array(line["z_mohm"], 3):
            for z in array(row, 3):
                for x in array(z, 2):
                    integer(x)
    horizon = None
    for label, state in m["states"].items():
        require(type(label) is str and label, "state label")
        fields(state, "base participation")
        for w in array(state["participation"], len(m["devices"])):
            integer(w, 1, 1000)
        require(array(state["base"], horizon), "empty horizon")
        horizon = len(state["base"])
        for step in state["base"]:
            for load in array(step, n):
                for x in array(load, 4):
                    integer(x)
    for d in m["devices"]:
        kind = d["kind"]
        require(kind in ("solar", "storage", "ev", "flex"), "kind")
        fields(d, "kind at profile kva" + (" battery" if kind == "storage" else ""))
        integer(d["at"], 0, n - 1)
        integer(d["kva"], 1)
        for p in array(d["profile"], horizon):
            integer(p, -1000, 1000)
            require(
                (kind != "solar" or p <= 0) and (kind != "ev" or p >= 0), "device sign"
            )
        if kind == "storage":
            initial, cap, terminal, charge, discharge = array(d["battery"], 5)
            integer(cap, 1)
            integer(initial, 0, cap)
            integer(terminal, 0, initial)
            integer(charge, 1, 1000)
            integer(discharge, 1, 1000)


def weights(m, label, mode):
    require(mode in ("independent", "coordinated"), "unknown region")
    return (
        m["states"][label]["participation"]
        if mode == "coordinated"
        else [1000] * len(m["devices"])
    )


def devices(m, k, mode):
    integer(k, 0)
    for label in m["states"]:
        for i, (d, w) in enumerate(zip(m["devices"], weights(m, label, mode))):
            if "battery" in d:
                e, cap, terminal, charge, discharge = d["battery"]
            for p in d["profile"]:
                watts = Fraction(k * p * w, 1000)
                require(abs(watts) <= d["kva"] * 1000, f"inverter {i}")
                if "battery" in d:
                    e += (
                        watts
                        * Fraction(m["minutes"], 60)
                        * (
                            Fraction(charge, 1000)
                            if p >= 0
                            else Fraction(1000, discharge)
                        )
                    )
                    require(0 <= e <= cap, f"energy {i}")
            if "battery" in d:
                require(e >= terminal, f"terminal {i}")


def vertices(m, label, t, k, mode):
    """Per-node outer hull. Each pair in milliwatts and millivars."""
    base = m["states"][label]["base"][t]
    terms = [[] for _ in base]
    for d, w in zip(m["devices"], weights(m, label, mode)):
        terms[d["at"]].append(d["profile"][t] * k * w)
    for (p, q, a, b), values in zip(base, terms):
        if mode == "coordinated":
            values = [sum(values)]
        lo = sum(min(x, 0) for x in values)
        hi = sum(max(x, 0) for x in values)
        yield [
            ((p + a * u) * 1000 + x, (q + b * u) * 1000)
            for u, x in product((-1, 1), (lo, hi))
        ]


def up(a, b):
    return -(-a // b)


def mag(x, y):
    return isqrt(x * x + y * y)


def norm(x, y):
    return isqrt(x * x + y * y) + 1 if x or y else 0


def cell(m, label, t, k, mode, witness):
    """Bottom-up current errors and top-down voltage errors, mA and mV."""
    lines = m["lines"]
    points = list(vertices(m, label, t, k, mode))
    current = []
    bounds = []
    for h, (row, poly) in enumerate(zip(array(witness, len(points)), points)):
        x, y, a, b, r = [integer(i) for i in array(row, 5)]
        require(r >= 0, "negative radius")
        low = mag(x, y) - r
        high = norm(x, y) + r
        require(low >= m["min_mv"] and high <= m["max_mv"], f"voltage {h}")
        bounds.append([low, high])
        # mV times mA gives microwatts. j=(a,b) approximates nodal current.
        err = m["error_va"] * 10**6
        residual = (
            max(
                norm(p * 1000 - x * a - y * b, q * 1000 - y * a + x * b)
                for p, q in poly
            )
            + err
        )
        power = max(norm(p * 1000, q * 1000) for p, q in poly) + err
        current.append(
            [a, b, up(residual + norm(a, b) * r, low), up(power * BILLION, low**2)]
        )
    for i in reversed(range(len(lines))):
        parent = lines[i]["parent"]
        if parent >= 0:
            for j in range(3):
                for c in range(4):
                    current[3 * parent + j][c] += current[3 * i + j][c]
    path = []
    for i, line in enumerate(lines):
        for j, zrow in enumerate(line["z_mohm"]):
            h = 3 * i + j
            a, b, di, _ = current[h]
            peak = norm(a, b) + di
            require(peak <= line["amps"][j] * 1000, f"thermal {h}")
            parent = line["parent"]
            if parent < 0:
                x, y = SOURCE[j]
                x, y, dv, lip = x * 1000, y * 1000, 0, 0
            else:
                x, y, dv, lip = path[3 * parent + j]
            # Accumulate nominal microvolt drop, mV disturbance, ppb slope.
            for (s, u), (a, b, di, l) in zip(zrow, current[3 * i : 3 * i + 3]):
                x -= s * a - u * b
                y -= s * b + u * a
                z = norm(s, u)
                tol = line["tolerance"]
                dv += up(z * (1000 * di + tol * (norm(a, b) + di)), 10**6)
                lip += up(z * (1000 + tol) * l, 10**6)
            path.append((x, y, dv, lip))
            cx, cy, _, _, r = witness[h]
            need = up(norm(x - 1000 * cx, y - 1000 * cy), 1000) + dv
            require(lip < BILLION, f"contraction {h}")
            require(need <= r, f"containment {h}")
            bounds[h].extend([peak, lip, need])
    return bounds


def verify(m, proof):
    validate(m)
    fields(proof, "model mode kw cells")
    require(
        json.dumps(m, sort_keys=True) == json.dumps(proof["model"], sort_keys=True),
        "stale model",
    )
    mode, k = proof["mode"], proof["kw"]
    devices(m, k, mode)
    cells = proof["cells"]
    require(
        type(cells) is dict and cells.keys() == m["states"].keys(), "incomplete states"
    )
    return {
        s: [
            cell(m, s, t, k, mode, c)
            for t, c in enumerate(array(cells[s], len(state["base"])))
        ]
        for s, state in m["states"].items()
    }


def main():
    try:
        if len(sys.argv) != 3:
            raise ValueError("usage: gridmargin-check CURRENT.json PROOF.json")
        m, p = map(read, sys.argv[1:])
        verify(m, p)
        print("VERIFIED", p["mode"], p["kw"], "kW scale", m["epoch"])
    except (
        OSError,
        ValueError,
        TypeError,
        LookupError,
        ArithmeticError,
        RecursionError,
    ) as exc:
        sys.exit(f"REJECTED: {exc}")


if __name__ == "__main__":
    main()
