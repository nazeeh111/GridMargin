"""Two pinned external test feeders. Keep upstream files outside the repository."""

import hashlib
import json
import re
import sys
from pathlib import Path

from gridmargin import capacity
from gridmargin.check import read

from .dss import DSS, challenge

SOURCES = {
    "ieee": (
        "tshort/OpenDSS/5005c668a72d20775f4c2d060feebb2866ba1d38/Distrib/IEEETestCases/13Bus",
        ["IEEE13Nodeckt.dss", "IEEELineCodes.DSS"],
    ),
    "smart": (
        "GRIDAPPSD/distopf/83e09102143f19784519583fc1b8b687abf98156/src/distopf/cases/dss/smartds_small/opendss",
        [
            "Master.dss",
            "Lines.dss",
            "LineCodes.dss",
            "Loads.dss",
            "PVSystems.dss",
            "Transformers.dss",
        ],
    ),
}


def snapshot(folder, name):
    raw = {f: (folder / name / f).read_bytes() for f in SOURCES[name][1]}
    pins = read(Path(__file__).with_name("pins.json"))[name]
    if {f: hashlib.sha256(b).hexdigest() for f, b in raw.items()} != pins:
        raise ValueError("upstream case digest mismatch")
    files = {f: b.decode().replace("\r\n", "\n") for f, b in raw.items()}
    if name == "ieee":
        text = (
            files["IEEE13Nodeckt.dss"]
            .split("BusCoords")[0]
            .replace("redirect IEEELineCodes.dss", files["IEEELineCodes.DSS"])
        )
    else:
        text = (
            files["Master.dss"]
            .split("new monitor")[0]
            .replace("Redirect LoadShapes.dss", "")
        )
        for f, src in files.items():
            if f != "Master.dss":
                text = text.replace("Redirect " + f, src)
        text = re.sub(r"(?i)\byearly=\S+", "", text)
        text += (
            "\nSet Voltagebases=[0.12, 0.208, 0.24, 0.48, 7.2, 12.47]\ncalcvoltagebases"
        )
    text = re.sub(r"/\*[\s\S]*?\*/", "", text)
    return "\n".join(
        line
        for line in text.splitlines()
        if line.strip() and not line.strip().lower().startswith(("!", "//", "solve"))
    )


def native(dss, src, load):
    dss.run(src)
    dss.run(f"set loadmult={load}")
    dss.solve()
    d = dss.lib
    volts = dss.vector("Circuit_Get_AllBusVmagPu")
    peak = 0
    active = d.Lines_Get_First()
    while active:
        amp = d.CktElement_Get_NormalAmps()
        if amp > 0:
            peak = max(
                peak, max(dss.vector("CktElement_Get_CurrentsMagAng")[::2]) / amp
            )
        active = d.Lines_Get_Next()
    return {
        "load": load,
        "nodes": d.Circuit_Get_NumNodes(),
        "min_pu": min(volts),
        "max_pu": max(volts),
        "peak_line_ratio": peak,
    }


def span(dss, name):
    # Isolate the first two consecutive three-phase lines and transplant into the
    # 1 kV experiment. No transformer, lateral or regulator equivalence is claimed.
    names = {
        "ieee": ["650632", "632670"],
        "smart": ["l(r:p1udt942-p1uhs0_1247)", "l(r:p1udt939-p1udt942)"],
    }[name]
    m = read("examples/harbor.json")
    m["topology"] = name + "-span"
    d = dss.lib
    for key, line in zip(names, m["lines"]):
        d.Lines_Set_Name(key.encode())
        if d.Lines_Get_Name().decode().lower() != key or d.Lines_Get_Phases() != 3:
            raise ValueError(key)
        length = d.Lines_Get_Length()
        r = dss.vector("Lines_Get_Rmatrix")
        x = dss.vector("Lines_Get_Xmatrix")
        line["z_mohm"] = [
            [[round(z[3 * i + j] * length * 1000) for z in (r, x)] for j in range(3)]
            for i in range(3)
        ]
    return m


def main(folder):
    dss = DSS()
    results = {}
    for name, (root, files) in SOURCES.items():
        hashes = {
            f: hashlib.sha256((folder / name / f).read_bytes()).hexdigest()
            for f in files
        }
        src = snapshot(folder, name)
        native_results = [native(dss, src, k) for k in (1, 1.2)]
        m = span(dss, name)
        results[name] = {
            "digests": hashes,
            "native": native_results,
            "span": m["lines"],
            "challenges": [],
        }
        for mode in ("independent", "coordinated"):
            for method in ("nonlinear", "convex"):
                try:
                    proof = capacity(m, 120, mode, method)
                    result = challenge(dss, m, proof)
                except ValueError as exc:
                    result = {"failure": str(exc), "mode": mode}
                results[name]["challenges"].append(dict(method=method, **result))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
