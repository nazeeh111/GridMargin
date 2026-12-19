"""Export a portable browser view with exact, prechecked region witnesses."""

import json
from pathlib import Path

from .engine import certify
from .scenarios import compare, upgrade


def render(m, upper=120):
    rows = []
    for r in compare(m, upper):
        model = upgrade(m, r["option"])
        rows.append(dict(**r, proof=certify(model, r["kw"], r["mode"])))
    data = json.dumps(rows, ensure_ascii=True).replace("<", "\\u003c")
    return (
        Path(__file__)
        .with_name("twin.html")
        .read_text(encoding="utf8")
        .replace("__DATA__", data)
    )
