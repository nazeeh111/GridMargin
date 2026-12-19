import argparse
import json
import sys
from pathlib import Path

from .check import read, verify
from .engine import capacity, certify
from .scenarios import compare, joint


def main():
    p = argparse.ArgumentParser(description="Offline AC envelope planning")
    p.add_argument(
        "action", choices=["capacity", "certify", "verify", "joint", "compare", "twin"]
    )
    p.add_argument("model")
    p.add_argument("--proof", help="input proof for verify, optional prior for certify")
    p.add_argument(
        "--strategy", choices=["cold", "warm", "basic", "selective"], default="cold"
    )
    p.add_argument(
        "--kw",
        type=int,
        help="required scale for certify or search ceiling (default 120)",
    )
    p.add_argument(
        "--mode", choices=["independent", "coordinated"], default="independent"
    )
    p.add_argument("--method", choices=["convex", "nonlinear"], default="nonlinear")
    p.add_argument("-o", "--output")
    a = p.parse_args()
    try:
        m = read(a.model)
        k = a.kw if a.kw is not None else 120
        if a.action == "joint":
            result = joint(m)
        elif a.action == "compare":
            result = list(compare(m, k))
        elif a.action == "verify":
            proof = read(a.proof)
            result = {
                "bounds": verify(m, proof),
                "kw": proof["kw"],
                "mode": proof["mode"],
            }
        elif a.action == "certify":
            if a.kw is None:
                p.error("supply --kw")
            result = certify(
                m,
                k,
                a.mode,
                a.method,
                prior=read(a.proof) if a.proof else None,
                strategy=a.strategy,
            )
        elif a.action == "twin":
            from .twin import render

            html = render(m, k)
            if a.output:
                Path(a.output).write_text(html, encoding="utf8")
            else:
                print(html)
            return
        else:
            result = capacity(m, k, a.mode, a.method)
        s = json.dumps(result, indent=2) + "\n"
        if a.output:
            Path(a.output).write_text(s, encoding="utf8")
        else:
            print(s)
    except (
        OSError,
        ValueError,
        TypeError,
        LookupError,
        ArithmeticError,
        RecursionError,
    ) as exc:
        sys.exit(f"WITHHOLD: {exc}")


if __name__ == "__main__":
    main()
