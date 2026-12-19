"""A strict joint counterexample, using a second replay with relaxed limits."""

import json
from copy import deepcopy

from gridmargin import certify, verify
from gridmargin.check import read, require


def violation(m):
    # Explicitly form the exact nominal specialization at k=42, state cloud, t=0.
    case = deepcopy(m)
    step = case["states"]["cloud"]["base"][0]
    for row in step:
        row[2:] = [0, 0]
    for d, fifths in zip(case["devices"], [1, 5, 5, 5], strict=True):
        watts, rem = divmod(42 * d["profile"][0] * fifths, 5)
        require(rem == 0, "noninteger example")
        step[d["at"]][0] += watts
    case["states"] = {"joint": {"base": [step], "participation": [1000]}}
    case["devices"] = [{"at": 0, "kind": "flex", "kva": 1, "profile": [0]}]
    case.update(min_mv=900000, max_mv=1100000, error_va=0, epoch="relaxed")
    for line in case["lines"]:
        line.update(tolerance=0, amps=[200] * 3)
    proof = certify(case, 0)
    b = verify(case, proof)["joint"][0]
    require(b[3][1] < m["min_mv"], "no strict violation")
    # For any two fixed points with every magnitude >= 900 V,
    # the max-norm slope is <= max path row sum of |Z| times
    # the all-node sum of |S| / 900^2. Use L1 upper bounds.
    total = sum(abs(p) + abs(q) for p, q, *_ in step)
    z = sum(
        max(sum(abs(r) + abs(x) for r, x in row) for row in line["z_mohm"])
        for line in case["lines"]
    )
    require(
        m["min_mv"] >= 900000 and z * total < 1000 * 900**2, "uniqueness unresolved"
    )
    return {
        "upper_mv": b[3][1],
        "slope_numerator": z * total,
        "slope_denominator": 1000 * 900**2,
        "proof": proof,
    }


if __name__ == "__main__":
    print(json.dumps(violation(read("examples/harbor.json")), indent=2))
