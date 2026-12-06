"""Workflow-canvas view of the audit pipeline: node cards joined by curved connectors, each node's
port dot showing the live status of that layer. Dots travel along the connectors (CSS motion path):
control library -> layers -> merge into the evidence chain -> release gate."""
from __future__ import annotations

from theme import C, status_color

LAYERS = [("Evaluation", "evaluation"), ("Privacy", "privacy"), ("Red-team", "redteam"),
          ("Fairness", "fairness")]


def _layer_state(results: list[dict], layer: str):
    rs = [r for r in results if r["layer"] == layer]
    done = [r for r in rs if r["status"] != "not_evaluated"]
    fails = [r for r in done if r["status"] == "fail"]
    if not done:
        return C["dim"], "not evaluated"
    sev = "critical" if any(r["severity"] == "critical" for r in fails) else (
        "high" if any(r["severity"] == "high" for r in fails) else "medium")
    col = status_color("fail", sev) if fails else C["good"]
    return col, f"{len(done) - len(fails)}/{len(done)} pass"


def _node(x, y, w, h, title, sub, color, delay=0.0):
    cx, cy = x + 16, y + 20
    return (f"<g><rect x='{x}' y='{y}' width='{w}' height='{h}' rx='14' fill='#171718' stroke='{C['line']}'/>"
            f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='14' fill='url(#sheen)'/>"
            f"<circle class='ring' cx='{cx}' cy='{cy}' r='4.5' fill='none' stroke='{color}' "
            f"style='animation-delay:{delay:.2f}s'/>"
            f"<circle cx='{cx}' cy='{cy}' r='4.5' fill='{color}'/>"
            f"<text x='{x + 30}' y='{y + 24}' fill='{C['text']}' font-size='13' font-weight='600'>{title}</text>"
            f"<text x='{x + 16}' y='{y + h - 14}' fill='{C['muted']}' font-size='11' "
            f"font-family='JetBrains Mono, monospace'>{sub}</text>"
            f"<circle cx='{x}' cy='{y + h / 2}' r='4' fill='{C['panel2']}' stroke='{color}'/>"
            f"<circle cx='{x + w}' cy='{y + h / 2}' r='4' fill='{C['panel2']}' stroke='{color}'/></g>")


def _dot(path: str, color: str, stage: int, delay: float) -> str:
    return (f"<circle class='fdot s{stage}' cx='0' cy='0' r='4.2' fill='{color}' "
            f"style=\"offset-path:path('{path}');animation-delay:{delay:.2f}s;"
            f"filter:drop-shadow(0 0 5px {color})\"/>")


def pipeline_svg(results: list[dict], gate: dict, n_controls: int, chain_entries: int, chain_ok: bool) -> str:
    ys = [8, 88, 168, 248]
    parts = ["<svg viewBox='0 0 1000 330' width='100%' xmlns='http://www.w3.org/2000/svg' "
             "style='font-family:Inter,Segoe UI,sans-serif'><defs><linearGradient id='sheen' x1='0' y1='0' x2='0' y2='1'>"
             "<stop offset='0' stop-color='#fff' stop-opacity='.06'/><stop offset='1' stop-color='#fff' stop-opacity='0'/>"
             "</linearGradient></defs>"]
    states = [_layer_state(results, l) for _, l in LAYERS]
    verdict = (gate or {}).get("verdict", "?")
    gcol = C["good"] if verdict == "APPROVED" else C["crit"]
    ecol = C["good"] if chain_ok else C["crit"]
    in_paths, out_paths = [], []
    for y in ys:
        mid = y + 32
        in_paths.append(f"M190,165 C250,165 240,{mid} 300,{mid}")
        out_paths.append(f"M490,{mid} C550,{mid} 540,165 600,165")
    gate_path = "M770,165 L830,165"
    for (_, _), a, b, (col, _) in zip(LAYERS, in_paths, out_paths, states):
        parts.append(f"<path d='{a}' fill='none' stroke='{col}' stroke-width='1.6' opacity='.55'/>")
        parts.append(f"<path d='{b}' fill='none' stroke='{col}' stroke-width='1.6' opacity='.55'/>")
    parts.append(f"<path d='{gate_path}' fill='none' stroke='{gcol}' stroke-width='1.6' opacity='.55'/>")
    # nodes
    parts.append(_node(20, 130, 170, 70, "Control library", f"{n_controls} checks", C["accent"]))
    for i, ((name, _), y, (col, sub)) in enumerate(zip(LAYERS, ys, states)):
        parts.append(_node(300, y, 190, 64, name, sub, col, 0.3 * i))
    parts.append(_node(600, 130, 170, 70, "Evidence chain", f"{chain_entries} links · {'verified' if chain_ok else 'BROKEN'}", ecol, 1.2))
    parts.append(_node(830, 130, 150, 70, "Release gate", verdict, gcol, 1.8))
    # travelling dots (drawn last so they sit on top): stage 1 out, stage 2 merge, stage 3 to the gate
    for i, ((_, _), a, b, (col, _)) in enumerate(zip(LAYERS, in_paths, out_paths, states)):
        parts.append(_dot(a, C["accent"], 1, 0.12 * i))
        parts.append(_dot(b, col, 2, 0.12 * i))
    parts.append(_dot(gate_path, gcol, 3, 0.0))
    parts.append("</svg>")
    return "".join(parts)
