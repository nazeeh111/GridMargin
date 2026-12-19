"""Mixed relative perturbations and independent power-error directions."""

import json
from copy import deepcopy
from itertools import product

from gridmargin import capacity, verify
from gridmargin.check import read
from gridmargin.engine import injections, solve

from .dss import DSS, run


def mixed(dss, m, mode):
    proof = capacity(m, 120, mode)
    k = proof["kw"]
    bounds = verify(m, proof)
    dv = di = bad = n = 0
    for s, t, sign, u in product(m["states"], range(2), (-1, 1), (-1, 1)):
        case = deepcopy(m)
        for i, line in enumerate(case["lines"]):
            for a, row in enumerate(line["z_mohm"]):
                for b, z in enumerate(row):
                    f = 1 + sign * (-1) ** (i + a + b) * line["tolerance"] / 1000
                    row[b] = [v * f for v in z]
        for h, load in enumerate(case["states"][s]["base"][t]):
            for j, v in enumerate([(9, 12), (-12, 9), (-9, -12), (12, -9)][h % 4]):
                load[j] += sign * v
        for x in (
            [[0, 1, 1, 1], [1, 0.5, 0.1, 0.35]]
            if mode == "independent"
            else [[1], [0.61]]
        ):
            n += 1
            v, i = run(dss, case, s, t, k, mode, x, u, 0)
            vr, _, ir = solve(case, injections(case, s, t, k, mode, x, u))
            dv = max(dv, max(abs(abs(a) - b) for a, b in zip(vr, v)))
            di = max(di, max(abs(abs(a) - b) for a, b in zip(ir, i)))
            bad += int(
                any(
                    not (lo <= a * 1000 <= hi and b * 1000 <= peak)
                    for a, b, (lo, hi, peak, *_) in zip(v, i, bounds[s][t])
                )
            )
    return {
        "mode": mode,
        "kw": k,
        "runs": n,
        "outside": bad,
        "max_delta_V": dv,
        "max_delta_A": di,
    }


if __name__ == "__main__":
    dss = DSS()
    m = read("examples/harbor.json")
    print(
        json.dumps(
            [mixed(dss, m, mode) for mode in ["independent", "coordinated"]], indent=2
        )
    )
