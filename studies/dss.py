"""Challenge the proof with DSS-Extensions' OpenDSS engine via the classic C API."""

import ctypes as c
import json
import os
from itertools import product
from pathlib import Path

from gridmargin import capacity, point, verify
from gridmargin.check import read
from gridmargin.scenarios import solo


class DSS:
    def __init__(self):
        self.lib = d = c.CDLL(os.environ["DSS_LIB"])
        for name in (
            "DSS_Get_Version",
            "Error_Get_Description",
            "Lines_Get_Bus1",
            "Lines_Get_Bus2",
            "Lines_Get_Name",
        ):
            getattr(d, name).restype = c.c_char_p
        for name in ("CktElement_Get_NormalAmps", "Lines_Get_Length"):
            getattr(d, name).restype = c.c_double
        d.DSS_Start.restype = c.c_uint16
        d.Solution_Get_Converged.restype = c.c_uint16
        if not d.DSS_Start(0):
            raise RuntimeError("DSS start")
        d.DSS_Set_AllowForms(0)
        d.DSS_Set_AllowEditor(0)
        d.DSS_Set_AllowDOScmd(0)
        d.DSS_Set_AllowChangeDir(0)

    def run(self, text):
        for line in text.splitlines():
            if line.strip():
                self.lib.Text_Set_Command(line.encode())
                if self.lib.Error_Get_Number():
                    raise ValueError((line, self.lib.Error_Get_Description().decode()))

    def vector(self, name):
        p = c.POINTER(c.c_double)()
        dims = (c.c_int32 * 4)()
        getattr(self.lib, name)(c.byref(p), dims)
        try:
            if not dims[0]:
                raise ValueError(name)
            return p[: dims[0]]
        finally:
            self.lib.DSS_Dispose_PDouble(c.byref(p))

    def solve(self):
        self.run("set maxiterations=100 tolerance=0.000000001\nsolve")
        if not self.lib.Solution_Get_Converged():
            raise ValueError("DSS nonconvergence")


def circuit(m, s, t, k, mode, x, u, z):
    # Independent translation of the contract, including signs and units.
    commands = [
        "clear",
        "new circuit.test bus1=src basekv=1.7320508075688772 pu=1 phases=3 r1=1e-6 x1=1e-6 r0=1e-6 x0=1e-6",
    ]
    for i, line in enumerate(m["lines"]):

        def matrix(a, line=line):
            factor = (1 + z * line["tolerance"] * 0.001) * 0.001
            return (
                "["
                + " | ".join(
                    " ".join(str(factor * v[a]) for v in row[: j + 1])
                    for j, row in enumerate(line["z_mohm"])
                )
                + "]"
            )

        if any(
            line["z_mohm"][a][b] != line["z_mohm"][b][a]
            for a, b in product(range(3), repeat=2)
        ):
            raise ValueError("DSS requires symmetric matrices")
        p = line["parent"]
        parent = "src" if p < 0 else f"b{p}"
        commands.append(
            f"new line.l{i} bus1={parent} bus2=b{i} phases=3 length=1 rmatrix={matrix(0)} xmatrix={matrix(1)} cmatrix=[0 | 0 0 | 0 0 0]"
        )
    state = m["states"][s]
    for node, (p, q, dp, dq) in enumerate(state["base"][t]):
        kw = (p + u * dp) / 1000
        for i, d in enumerate(m["devices"]):
            if d["at"] == node:
                command = (
                    x[i]
                    if mode == "independent"
                    else x[0] * state["participation"][i] * 0.001
                )
                kw += k * d["profile"][t] * 0.001 * command
        commands.append(
            f"new load.d{node} bus1=b{node // 3}.{node % 3 + 1} phases=1 conn=wye kv=1 model=1 kw={kw} kvar={(q + u * dq) * 0.001} vminpu=.5 vmaxpu=1.5"
        )
    return "\n".join(commands) + "\n"


def run(dss, m, s, t, k, mode, x, u, z):
    dss.run(circuit(m, s, t, k, mode, x, u, z))
    dss.solve()
    volts = []
    amps = []
    for i in range(len(m["lines"])):
        if dss.lib.Circuit_SetActiveBus(f"b{i}".encode()) < 0:
            raise ValueError("bus")
        volts.extend(dss.vector("Bus_Get_VMagAngle")[::2])
        if dss.lib.Circuit_SetActiveElement(f"Line.l{i}".encode()) < 0:
            raise ValueError("line")
        amps.extend(dss.vector("CktElement_Get_CurrentsMagAng")[:6:2])
    return volts, amps


def challenge(dss, m, proof):
    bounds = verify(m, proof)
    k, mode = proof["kw"], proof["mode"]
    total = bad = 0
    dv = di = 0
    for s, state in m["states"].items():
        for t in range(len(state["base"])):
            n = len(m["devices"]) if mode == "independent" else 1
            for x in product((0, 1), repeat=n):
                for u, z in product((-1, 1), repeat=2):
                    v, i = run(dss, m, s, t, k, mode, x, u, z)
                    ref = point(m, s, t, k, mode, x, u, z)
                    dv = max(dv, max(abs(a - b) for a, b in zip(v, ref["volts"])))
                    di = max(di, max(abs(a - b) for a, b in zip(i, ref["amps"])))
                    total += 1
                    if any(
                        not (lo <= a * 1000 <= hi and b * 1000 <= peak)
                        for a, b, (lo, hi, peak, *_) in zip(v, i, bounds[s][t])
                    ):
                        bad += 1
    return {
        "kw": k,
        "mode": mode,
        "runs": total,
        "outside": bad,
        "max_delta_V": dv,
        "max_delta_A": di,
    }


if __name__ == "__main__":
    dss = DSS()
    m = read("examples/harbor.json")
    case = [m, "cloud", 0, 42, "independent", [0.2, 1, 1, 1], 0, 0]
    Path("native/harbor.dss").write_text(
        circuit(*case) + "set tolerance=0.000000001\nsolve\n"
    )
    out = {
        "version": dss.lib.DSS_Get_Version().decode(),
        "joint": run(dss, *case),
        "alone": [
            run(dss, solo(m, i), "cloud", 0, 42, "independent", [x], 0, 0)
            for i, x in enumerate(case[5])
        ],
        "challenges": [],
    }
    for mode, method in product(
        ("independent", "coordinated"), ("nonlinear", "convex")
    ):
        out["challenges"].append(
            dict(method=method, **challenge(dss, m, capacity(m, 120, mode, method)))
        )
    print(json.dumps(out, indent=2))
