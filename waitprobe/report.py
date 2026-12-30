"""Build a self-contained report. The browser only displays recorded evidence."""

from __future__ import annotations

import json
from dataclasses import asdict
from importlib.resources import files

from .checks import Finding, check, reply
from .coverage import Coverage, coverage
from .protocol import Trace


def render(
    trace: Trace,
    findings: list[Finding] | None = None,
    stats: Coverage | None = None,
    shortfall: str | None = None,
) -> str:
    """Attach findings to their exact trial and frame, including blocked attempts."""
    if findings is None:
        findings = check(trace)
    stats = stats or coverage(trace)
    issues: list[list[list[object]]] = [[] for _ in trace["trials"]]
    index = {tuple(tuple(b) for b in t["schedule"]): i for i, t in enumerate(trace["trials"])}
    for f in findings:
        issues[index[f.plan]].append([f.step, f.code, f.key, f.expected, f.observed])
    data = {
        "trace": trace,
        "stats": asdict(stats),
        "replies": {k: reply(k) for k in trace["keys"]},
        "issues": issues,
        "shortfall": shortfall,
    }
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=True)
    # Even inside application/json an HTML parser recognizes a closing script tag.
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    page = files("waitprobe").joinpath("report.html").read_text(encoding="utf-8")
    return page.replace("__WAITPROBE_DATA__", payload)
