"""Writes docs/figures/architecture-{light,dark}.svg. Run: python docs/make_architecture.py"""

from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).resolve().parent / "figures"
# The case study's own tokens (case-study.css).
THEMES = {
    "light": {"bg": "#ffffff", "box": "#f3f6f5", "ink": "#10252a", "ink2": "#425154", "line": "#b4c4c4",
              "accent": "#0e6f7a", "accent_bg": "#e3f0f0"},
    "dark": {"bg": "#071a1e", "box": "#0d262b", "ink": "#e6edef", "ink2": "#b7c7c8", "line": "#3c5c62",
             "accent": "#5cc6d0", "accent_bg": "#123a40"},
}


def box(x, y, w, h, title, lines, t, accent=False):
    fill, stroke = (t["accent_bg"], t["accent"]) if accent else (t["box"], t["line"])
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" '
           'stroke-width="1.5"/>',
           f'<text x="{x + 14}" y="{y + 24}" font-weight="600" fill="{t["ink"]}">{title}</text>']
    for i, line in enumerate(lines):
        out.append(f'<text x="{x + 14}" y="{y + 46 + i * 18}" font-size="12.5" fill="{t["ink2"]}">{line}</text>')
    return "\n".join(out)


def arrow(x1, y1, x2, y2, label, t, dy=-8, dashed=False, anchor="middle"):
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{t["ink2"]}" stroke-width="1.5"{dash} '
            f'marker-end="url(#arrow)"/>'
            + (f'<text x="{mx}" y="{my + dy}" font-size="12" text-anchor="{anchor}" fill="{t["ink2"]}">{label}</text>'
               if label else ""))


def svg(t: dict) -> str:
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 470" width="1040" height="470" '
        'font-family="Inter, Helvetica Neue, Helvetica, Arial, sans-serif" font-size="14" role="img" '
        'aria-labelledby="title desc">',
        '<title id="title">Claims desk MCP architecture</title>',
        '<desc id="desc">A model calls tools through an MCP client (Claude Code or the eval harness). The client '
        'talks to the claims-desk MCP server over stdio, or over Streamable HTTP with an OAuth bearer token from '
        'Keycloak. The server checks identity and role, rate-limits, audits, runs one of eight tools against SQLite, '
        'asks a person to confirm status changes, and emits OpenTelemetry traces.</desc>',
        f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{t["ink2"]}"/></marker></defs>',
        f'<rect width="1040" height="470" fill="{t["bg"]}"/>',
        box(20, 150, 190, 110, "Model", ["Claude Haiku, Sonnet", "or Opus 5.5; Qwen3-8B", "on Modal"], t),
        box(290, 150, 200, 110, "MCP client",
            ["Claude Code, or the eval", "harness (logs every call)", "shows confirmations"], t),
        box(600, 110, 270, 210, "Claims-desk MCP server", [
            "Guard: caller and role per request,", "tools/list filtered by role,", "rate limit, size cap, audit",
            "8 tools with typed schemas", "check_coverage runs the rules table", "status change: input_required,",
            "then a person confirms"], t, accent=True),
        box(905, 150, 120, 110, "SQLite", ["claims.db", "synthetic,", "~5,000 claims"], t),
        box(600, 20, 270, 62, "Keycloak (OAuth 2.1 issuer)", ["scopes claims.read / write / admin"], t),
        box(290, 330, 200, 70, "Person", ["accepts or declines a", "status change"], t),
        box(600, 360, 125, 70, "Audit log", ["JSON lines"], t),
        box(745, 360, 125, 70, "Traces", ["OpenTelemetry"], t),
        arrow(210, 205, 288, 205, "tool calls", t),
        arrow(490, 195, 598, 195, "stdio, or HTTP", t),
        arrow(490, 225, 598, 225, "+ bearer token", t, dy=18),
        arrow(870, 205, 903, 205, "", t),
        arrow(390, 148, 598, 52, "token (auth code + PKCE)", t, dy=-12, dashed=True, anchor="end"),
        arrow(735, 108, 735, 84, "", t, dashed=True),
        f'<text x="745" y="100" font-size="12" fill="{t["ink2"]}">JWKS: signature, issuer, audience</text>',
        arrow(390, 262, 390, 328, "", t),
        f'<text x="400" y="300" font-size="12" fill="{t["ink2"]}">confirm?</text>',
        arrow(662, 322, 662, 358, "", t),
        arrow(807, 322, 807, 358, "", t),
        "</svg>",
    ]
    return "\n".join(parts)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, t in THEMES.items():
        (OUT / f"architecture-{name}.svg").write_text(svg(t) + "\n")
    print("wrote", OUT / "architecture-light.svg", "and dark")
