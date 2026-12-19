from copy import deepcopy

from .engine import capacity, certify, point


def solo(m, i):
    return dict(
        m,
        devices=[m["devices"][i]],
        states={
            s: dict(a, participation=[a["participation"][i]])
            for s, a in m["states"].items()
        },
    )


def joint(m):
    choices = [0.2, 1, 1, 1]
    alone = []
    for i, d in enumerate(m["devices"]):
        one = solo(m, i)
        certify(one, 42)
        alone.append(
            dict(
                kind=d["kind"],
                verified_kw=42,
                **point(one, "cloud", 0, 42, "independent", [choices[i]]),
            )
        )
    return {
        "scale_kw": 42,
        "commands": choices,
        "alone": alone,
        "joint": point(m, "cloud", 0, 42, "independent", choices),
    }


def upgrade(m, option):
    model = deepcopy(m)
    if option not in ("existing", "ampacity", "conductor", "both"):
        raise ValueError(option)
    for line in model["lines"]:
        if option in ("ampacity", "both"):
            line["amps"] = [a * 3 // 2 for a in line["amps"]]
        if option in ("conductor", "both"):
            line["z_mohm"] = [
                [[round(x * 0.6) for x in z] for z in row] for row in line["z_mohm"]
            ]
    if option != "existing":
        model["topology"] += "-" + option
    return model


def compare(m, upper=120):
    for option in ("existing", "ampacity", "conductor", "both"):
        model = upgrade(m, option)
        for mode in ("independent", "coordinated"):
            proof = capacity(model, upper, mode)
            try:
                certify(model, proof["kw"] + 1, mode)
                reason = "search ceiling"
            except ValueError as e:
                reason = str(e)
            yield {
                "option": option,
                "mode": mode,
                "kw": proof["kw"],
                "next_rejection": reason,
            }
