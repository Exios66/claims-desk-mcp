"""Case-study figures and tables from eval results.

Reads results/experiments-<split>.json (written by `python -m evals.experiments --run`; the older
results/experiments.json is read if there is no per-split index) or explicit run folders, and writes
to docs/figures/:

  <figure>-light.svg, <figure>-dark.svg   the same chart stepped for each theme (Quarto picks one)
  <figure>.md                             the table view of the same numbers
  results.md                              headline table for the README
  confirmatory.md                         the pre-registered tests and their decisions (evals/compare.py)

Figures (one per experiment, plus the overview): success-by-model, toolbox-size, error-types,
cost-vs-success, descriptions, result-format.

Design follows the dataviz reference palette: the two ablation models get the categorical colours
(Haiku 5.5 blue, Qwen3.7-Flash orange; Sonnet and Opus on the direct path keep orange and aqua), every
other roster model is neutral grey and named by its direct label, validated for colour-vision deficiency in light and
dark (scripts in the dataviz skill; all checks pass). Text stays in ink colours; every mark is direct-
labelled or named on an axis, and every figure has a table view. Thin marks: dots with surface rings,
2px lines, hairline grids, no dual axes.

Usage:
  python -m evals.report                       # from results/experiments-test.json
  python -m evals.report --split dev           # the dev pilot
  python -m evals.report --runs results/A results/B --out /tmp/figs
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.registry import roster

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures"

# Surfaces, inks and the first two series colors are the portfolio's tokens (docs/case-study.css and the
# portfolio's --chart-1 and --chart-2), so a chart sits on the page without a box of its own around it.
THEMES = {
    "light": {"surface": "#ffffff", "ink": "#10252a", "ink2": "#425154", "grid": "#dce5e4", "axis": "#b4c4c4",
              "series": {"claude-haiku-5-5": "#008b9a", "claude-sonnet-5-5": "#4f5fc4",
                         "claude-opus-5-5": "#b32474", "anthropic/claude-haiku-5.5": "#008b9a",
                         "qwen/qwen3.7-flash": "#4f5fc4"}, "other": "#5f7073"},
    "dark": {"surface": "#071a1e", "ink": "#e6edef", "ink2": "#b7c7c8", "grid": "#1d3a40", "axis": "#3c5c62",
             "series": {"claude-haiku-5-5": "#2aa3b0", "claude-sonnet-5-5": "#7c86f0",
                        "claude-opus-5-5": "#ff84c2", "anthropic/claude-haiku-5.5": "#2aa3b0",
                        "qwen/qwen3.7-flash": "#7c86f0"}, "other": "#9fb2b4"},
}
MODEL_ORDER = [*roster().ids, "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]
NICE = {"claude-haiku-5-5": "Haiku 5.5", "claude-sonnet-5-5": "Sonnet 5.5", "claude-opus-5-5": "Opus 5.5",
        "qwen3-8b": "Qwen3-8B (open weights)"}
METRICS = [("task_success", "Task success"), ("first_tool_correct", "First tool right"),
           ("sequence_correct", "Tool sequence right"), ("args_exact", "Arguments exact")]
ERRORS = [("wrong_tool", "Wrong tool"), ("wrong_argument", "Wrong argument"), ("missed_call", "Missed call"),
          ("extra_call", "Extra call"), ("failed_refusal", "Failed refusal")]
GPU_USD_PER_HOUR = 1.95  # Modal L40S list price, late 2026; override with --gpu-usd-per-hour


@dataclass
class Run:
    path: Path
    config: dict[str, Any]
    summary: dict[str, Any]

    @property
    def model(self) -> str:
        return self.config["model"]

    def metric(self, name: str) -> tuple[float, float, float]:
        m = self.summary["metrics"].get(name, {})
        lo, hi = (m.get("ci95") or [math.nan, math.nan])
        return m.get("mean", math.nan), lo, hi

    def slice_success(self, slice_: str) -> tuple[float, float, float]:
        s = self.summary["by_slice"].get(slice_, {})
        lo, hi = (s.get("ci95") or [math.nan, math.nan])
        return s.get("task_success", math.nan), lo, hi

    def cost_per_success(self, gpu_usd_per_hour: float) -> float | None:
        c = self.summary.get("cost")
        if c and c.get("per_success_usd"):
            return c["per_success_usd"]
        if self.config.get("backend") == "openai" and self.config.get("wall_s"):
            successes = self.metric("task_success")[0] * self.summary["n_episodes"]
            return self.config["wall_s"] / 3600 * gpu_usd_per_hour / successes if successes else None
        return None


def load(path: Path) -> Run:
    return Run(path, json.loads((path / "config.json").read_text()), json.loads((path / "summary.json").read_text()))


def name(model: str) -> str:
    m = roster().get(model)
    return NICE.get(model) or (m.label if m else model)


def run_label(r: Run) -> str:
    """The model's name, marked when more than the registered share of its episodes never completed."""
    return name(r.model) + (" (degraded)" if r.summary.get("degraded") else "")


def order(runs: list[Run]) -> list[Run]:
    rank = {m: i for i, m in enumerate(MODEL_ORDER)}
    return sorted(runs, key=lambda r: (rank.get(r.model, 99), r.model))


# ---------------------------------------------------------------- drawing


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def style(theme: str):
    t = THEMES[theme]
    plt = _plt()
    plt.rcParams.update({
        "figure.facecolor": t["surface"], "axes.facecolor": t["surface"], "savefig.facecolor": t["surface"],
        "text.color": t["ink"], "axes.labelcolor": t["ink2"], "xtick.color": t["ink2"], "ytick.color": t["ink2"],
        "axes.edgecolor": t["axis"], "axes.linewidth": 1.0, "grid.color": t["grid"], "grid.linewidth": 1.0,
        "grid.linestyle": "-", "axes.grid": False, "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
        "axes.titlecolor": t["ink"], "font.family": "sans-serif",
        "font.sans-serif": ["Inter", "Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
        "svg.fonttype": "none", "svg.hashsalt": "claims-desk", "axes.spines.top": False, "axes.spines.right": False,
    })
    return plt, t


def color(t: dict, model: str) -> str:
    return t["series"].get(model, t["other"])


def dot(ax, x, y, c, t, size=8):
    """A dot with a 2px surface ring, as the mark spec asks."""
    ax.plot([x], [y], "o", ms=size, mfc=c, mec=t["surface"], mew=2, zorder=3)


def finish(fig, ax_list, path_stem: Path, theme: str) -> Path:
    for ax in ax_list:
        ax.tick_params(length=0)
    out = path_stem.parent / f"{path_stem.name}-{theme}.svg"
    fig.savefig(out, bbox_inches="tight", metadata={"Date": None})
    _plt().close(fig)
    return out


def pct_floor(values) -> float:
    """Percent axes start at 50% when every value (CI bounds included) is at least 50%, which zooms in on the
    differences that matter; otherwise at 0%. Charts that start at 50% say so."""
    return 0.5 if min(values, default=0) >= 0.5 else 0.0


def floor_note(floor: float) -> str:
    return " (axis starts at 50%)" if floor else ""


def pct_ticks(floor: float) -> list[float]:
    return [0.5, 0.75, 1.0] if floor else [0, 0.5, 1.0]


def pct_axis(ax, t, floor: float = 0.0, axis: str = "x"):
    ticks = pct_ticks(floor)
    lim, set_ticks, set_labels = ((ax.set_xlim, ax.set_xticks, ax.set_xticklabels) if axis == "x"
                                  else (ax.set_ylim, ax.set_yticks, ax.set_yticklabels))
    lim(floor - 0.01, 1.01)
    set_ticks(ticks)
    set_labels([f"{100 * v:.0f}%" for v in ticks])
    ax.grid(axis=axis, color=t["grid"])
    ax.set_axisbelow(True)


# ---------------------------------------------------------------- figures


def fig_success(runs: list[Run], stem: Path) -> str:
    runs = order(runs)
    floor = pct_floor(v for r in runs for k, _ in METRICS for v in r.metric(k))
    for theme in THEMES:
        plt, t = style(theme)
        fig, axes = plt.subplots(1, len(METRICS), figsize=(10, 0.55 * len(runs) + 1.4), sharey=True)
        for ax, (key, label) in zip(axes, METRICS, strict=True):
            for i, r in enumerate(runs):
                mean, lo, hi = r.metric(key)
                c = color(t, r.model)
                ax.plot([lo, hi], [i, i], color=c, lw=2, solid_capstyle="round", zorder=2)
                dot(ax, mean, i, c, t)
                ax.annotate(f"{100 * mean:.0f}%", (hi, i), xytext=(6, 0), textcoords="offset points",
                            va="center", fontsize=9, color=t["ink"])
            ax.set_title(label, loc="left")
            pct_axis(ax, t, floor)
            ax.set_ylim(-0.6, len(runs) - 0.4)
            ax.invert_yaxis()
            ax.spines["left"].set_visible(False)
        axes[0].set_yticks(range(len(runs)))
        axes[0].set_yticklabels([run_label(r) for r in runs], color=t["ink"])
        fig.suptitle("Held-out test cases, 3 runs per case. Dot = mean, line = 95% CI."
                     + (" Axes start at 50%." if floor else ""), x=0.01, ha="left", fontsize=10, color=t["ink2"])
        fig.tight_layout()
        finish(fig, axes, stem, theme)
    rows = ["| Model | " + " | ".join(label for _, label in METRICS) + " |", "|---|" + "---|" * len(METRICS)]
    for r in runs:
        cells = [f"{100 * m:.1f}% ({100 * lo:.1f}–{100 * hi:.1f})" for m, lo, hi in (r.metric(k) for k, _ in METRICS)]
        rows.append(f"| {run_label(r)} | " + " | ".join(cells) + " |")
    return "\n".join(rows)


def _pairs_chart(pairs: list[tuple[Run, Run]], metric_fn, labels: tuple[str, str], title: str, stem: Path,
                 axis_label: str) -> str:
    """Dumbbell: one row per model, a hollow dot for the first arm, a filled dot for the second, values at right."""
    from matplotlib.lines import Line2D

    pairs = sorted(pairs, key=lambda p: MODEL_ORDER.index(p[0].model) if p[0].model in MODEL_ORDER else 99)
    floor = pct_floor(metric_fn(r)[0] for pair in pairs for r in pair)
    for theme in THEMES:
        plt, t = style(theme)
        fig, ax = plt.subplots(figsize=(7, 0.6 * len(pairs) + 1.5))
        for i, (a, b) in enumerate(pairs):
            (ma, _, _), (mb, _, _) = metric_fn(a), metric_fn(b)
            c = color(t, a.model)
            ax.plot([ma, mb], [i, i], color=t["axis"], lw=2, zorder=1)
            ax.plot([ma], [i], "o", ms=8, mfc=t["surface"], mec=c, mew=2, zorder=3)  # hollow: first arm
            dot(ax, mb, i, c, t, size=9)                                            # filled: second arm
            ax.annotate(f"{100 * ma:.1f}% → {100 * mb:.1f}%  ({100 * (mb - ma):+.1f} pts)", (1.0, i),
                        xycoords=("axes fraction", "data"), xytext=(12, 0), textcoords="offset points",
                        va="center", fontsize=9, color=t["ink"])
        ax.set_yticks(range(len(pairs)))
        ax.set_yticklabels([run_label(a) for a, _ in pairs], color=t["ink"])
        ax.set_ylim(-0.7, len(pairs) - 0.3)
        ax.invert_yaxis()
        ax.spines["left"].set_visible(False)
        pct_axis(ax, t, floor)
        ax.set_xlabel(axis_label + floor_note(floor))
        ax.set_title(title, loc="left")
        handles = [Line2D([], [], ls="", marker="o", ms=8, mfc=t["surface"], mec=t["ink2"], mew=2, label=labels[0]),
                   Line2D([], [], ls="", marker="o", ms=9, mfc=t["ink2"], mew=0, label=labels[1])]
        ax.legend(handles=handles, loc="upper left", frameon=False, ncol=2, fontsize=9, labelcolor=t["ink"],
                  handletextpad=0.3, columnspacing=1.2, borderaxespad=0.2)
        fig.tight_layout()
        finish(fig, [ax], stem, theme)
    rows = [f"| Model | {labels[0]} | {labels[1]} | {labels[1]} − {labels[0]} |", "|---|---|---|---|"]
    for a, b in pairs:
        (ma, la, ha), (mb, lb, hb) = metric_fn(a), metric_fn(b)
        rows.append(f"| {run_label(a)} | {100 * ma:.1f}% ({100 * la:.1f}–{100 * ha:.1f}) | "
                    f"{100 * mb:.1f}% ({100 * lb:.1f}–{100 * hb:.1f}) | {100 * (mb - ma):+.1f} pts |")
    return "\n".join(rows)


def fig_errors(runs: list[Run], stem: Path) -> str:
    runs = order(runs)
    top = max([r.summary["error_types"].get(k, 0) for r in runs for k, _ in ERRORS] + [0.02])
    step = 0.01 if top <= 0.05 else 0.05
    ticks = [step * k for k in range(int(top / step) + 2)]
    for theme in THEMES:
        plt, t = style(theme)
        fig, axes = plt.subplots(1, len(ERRORS), figsize=(11, 0.5 * len(runs) + 1.5), sharey=True)
        for ax, (key, label) in zip(axes, ERRORS, strict=True):
            for i, r in enumerate(runs):
                v = r.summary["error_types"].get(key, 0)
                c = color(t, r.model)
                if v:
                    ax.plot([0, v], [i, i], color=c, lw=2, solid_capstyle="round", zorder=2)
                    dot(ax, v, i, c, t)
                else:  # nothing to draw: a small hollow ring marks the zero
                    ax.plot([0], [i], "o", ms=6, mfc=t["surface"], mec=t["axis"], mew=1.5, zorder=3)
                ax.annotate(f"{100 * v:.1f}%", (v, i), xytext=(8, 0), textcoords="offset points", va="center",
                            fontsize=9, color=t["ink"] if v else t["ink2"])
            ax.set_xlim(-ticks[-1] * 0.06, ticks[-1] * 1.25)
            ax.set_xticks(ticks)
            ax.set_xticklabels([f"{100 * v:.0f}%" for v in ticks])
            ax.grid(axis="x", color=t["grid"])
            ax.set_axisbelow(True)
            ax.set_title(label, loc="left")
            ax.set_ylim(-0.6, len(runs) - 0.4)
            ax.invert_yaxis()
            ax.spines["left"].set_visible(False)
            ax.spines["bottom"].set_color(t["axis"])
        axes[0].set_yticks(range(len(runs)))
        axes[0].set_yticklabels([run_label(r) for r in runs], color=t["ink"])
        fig.suptitle("Share of held-out test episodes with each kind of error (an episode can have several)",
                     x=0.01, ha="left", fontsize=10, color=t["ink2"])
        fig.tight_layout()
        finish(fig, axes, stem, theme)
    rows = ["| Model | " + " | ".join(label for _, label in ERRORS) + " |", "|---|" + "---|" * len(ERRORS)]
    for r in runs:
        rows.append(f"| {run_label(r)} | " + " | ".join(f"{100 * r.summary['error_types'].get(k, 0):.1f}%"
                                                      for k, _ in ERRORS) + " |")
    return "\n".join(rows)


def fig_cost(runs: list[Run], stem: Path, gpu_usd_per_hour: float) -> str:
    runs = [r for r in order(runs) if r.cost_per_success(gpu_usd_per_hour)]
    for theme in THEMES:
        plt, t = style(theme)
        fig, ax = plt.subplots(figsize=(7, 4.2))
        xs = [r.cost_per_success(gpu_usd_per_hour) for r in runs]
        floor = pct_floor(v for r in runs for v in r.metric("task_success"))
        for r in runs:
            x = r.cost_per_success(gpu_usd_per_hour)
            mean, lo, hi = r.metric("task_success")
            c = color(t, r.model)
            ax.plot([x, x], [lo, hi], color=c, lw=2, solid_capstyle="round", zorder=2)
            dot(ax, x, mean, c, t, size=9)
            right = x == max(xs)
            ax.annotate(run_label(r), (x, mean), xytext=(-10 if right else 10, 0), textcoords="offset points",
                        va="center", ha="right" if right else "left", fontsize=9.5, color=t["ink"])
        ax.set_xscale("log")
        ax.set_xlim(min(xs) / 1.6, max(xs) * 1.4)
        pct_axis(ax, t, floor, axis="y")
        from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

        ax.xaxis.set_major_locator(LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:g}"))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel("Cost per successful task (USD, log scale)")
        ax.set_ylabel("Task success" + floor_note(floor))
        ax.set_title("Cost per successful task vs success rate", loc="left")
        fig.tight_layout()
        finish(fig, [ax], stem, theme)
    rows = ["| Model | Task success | Cost per task | Cost per successful task |", "|---|---|---|---|"]
    for r in runs:
        c = r.summary.get("cost") or {}
        per_task = f"${c['per_task_usd']:.5f}" if c.get("per_task_usd") else "GPU time"
        rows.append(f"| {run_label(r)} | {100 * r.metric('task_success')[0]:.1f}% | {per_task} | "
                    f"${r.cost_per_success(gpu_usd_per_hour):.5f} |")
    return "\n".join(rows)


# ---------------------------------------------------------------- assembly


def index_path(results: Path, split: str = "test") -> Path | None:
    for p in (results / f"experiments-{split}.json", results / "experiments.json"):
        if p.exists():
            return p
    return None


def from_index(results: Path, split: str = "test") -> dict[str, list[Run]]:
    path = index_path(results, split)
    if path is None:
        raise FileNotFoundError(f"no experiments index for the {split} split in {results}")
    index = json.loads(path.read_text())
    out: dict[str, list[Run]] = {}
    for exp, spec in index.items():
        out[exp] = [load(results / a["results"]) for a in spec["arms"] if a.get("results")]
    return out


def arm_of(r: Run) -> tuple:
    c = r.config
    return (c.get("descriptions", "full"), bool(c.get("decoys")), c.get("result_format", "json"))


def build(groups: dict[str, list[Run]], out: Path, gpu_usd_per_hour: float = GPU_USD_PER_HOUR,
          results: Path | None = None) -> list[str]:
    """Every figure and table. With `results`, the confirmatory table is written first (test split only)."""
    out.mkdir(parents=True, exist_ok=True)
    made = []
    if results is not None:
        from evals.compare import write_confirmatory

        if write_confirmatory(results, out):
            made.append("confirmatory")
            if (out / "sensitivity-h1.md").exists():
                made.append("sensitivity-h1")
        from evals.secondary import write as write_secondary

        if write_secondary(results, out):
            made += ["secondary", "exploratory-failures"]

    def write_table(stem: str, md: str, caption: str) -> None:
        (out / f"{stem}.md").write_text(f"{caption}\n\n{md}\n")
        made.append(stem)

    base = [r for r in groups.get("1-models", []) if arm_of(r) == ("full", False, "json")]
    if base:
        write_table("success-by-model", fig_success(base, out / "success-by-model"),
                    "Tool use by model on held-out test cases (mean, 95% CI).")
        write_table("error-types", fig_errors(base, out / "error-types"), "Share of episodes with each error type.")
        if any(r.cost_per_success(gpu_usd_per_hour) for r in base):
            write_table("cost-vs-success", fig_cost(base, out / "cost-vs-success", gpu_usd_per_hour),
                        "Cost per successful task and success rate.")

    def pairs(exp: str, a_arm: tuple, b_arm: tuple) -> list[tuple[Run, Run]]:
        rs = groups.get(exp, [])
        by = {(r.model, arm_of(r)): r for r in rs}
        return [(by[(m, a_arm)], by[(m, b_arm)]) for m in sorted({r.model for r in rs})
                if (m, a_arm) in by and (m, b_arm) in by]

    p = pairs("2-descriptions", ("terse", False, "json"), ("full", False, "json"))
    if p:
        write_table("descriptions", _pairs_chart(p, lambda r: r.metric("task_success"), ("one-liners", "full"),
                                                 "Tool descriptions: one-liners vs full, task success",
                                                 out / "descriptions", "Task success, held-out test cases"),
                    "Task success with one-line vs full tool descriptions.")
    p = pairs("3-toolbox", ("full", False, "json"), ("full", True, "json"))
    if p:
        write_table("toolbox-size", _pairs_chart(p, lambda r: r.metric("first_tool_correct"), ("8 tools", "25 tools"),
                                                 "First tool right as the toolbox grows from 8 to 25 tools",
                                                 out / "toolbox-size", "First tool right"),
                    "Tool selection with 8 tools vs 25 (17 decoys).")
    p = pairs("4-results", ("full", False, "text"), ("full", False, "json"))
    if p:
        write_table("result-format", _pairs_chart(p, lambda r: r.slice_success("multi_step"), ("prose", "JSON"),
                                                  "Multi-step success: prose tool results vs structured JSON",
                                                  out / "result-format", "Task success, multi-step slice"),
                    "Multi-step task success with prose vs structured tool results (secondary outcome S2; the "
                    "confirmatory H4 test uses every tool-using case).")
    if base:
        lines = ["| Model | Task success | First tool right | Arguments exact | Cost per task |",
                 "|---|---|---|---|---|"]
        for r in order(base):
            c = (r.summary.get("cost") or {}).get("per_task_usd")
            lines.append(f"| {run_label(r)} | {100 * r.metric('task_success')[0]:.1f}% | "
                         f"{100 * r.metric('first_tool_correct')[0]:.1f}% | {100 * r.metric('args_exact')[0]:.1f}% | "
                         f"{'$' + format(c, '.5f') if c else 'GPU time'} |")
        (out / "results.md").write_text("\n".join(lines) + "\n")
        made.append("results")
    (out / "results-section.md").write_text(results_section(made, groups))
    return made


# (stem, title, caption), grouped as the plan orders the Results: confirmatory, then secondary, then exploratory.
FIGURES = {
    "confirmatory": [
        ("success-by-model", "Tool use by model (H1)", "Experiment 1. Held-out test cases, three runs per case."),
        ("descriptions", "Tool descriptions (H2)", "Experiment 2. Same tools, one-line vs full descriptions."),
        ("toolbox-size", "Toolbox size (H3)", "Experiment 3. The same tasks with 17 decoy tools added."),
    ],
    "secondary": [
        ("result-format", "Structured vs prose results (S2)", "Experiment 4, secondary outcome S2: multi-step slice."),
        ("cost-vs-success", "Cost per successful task (S5)",
         "Experiment 1, secondary outcome S5. Billed cost as OpenRouter reports it."),
    ],
    "exploratory": [
        ("error-types", "Where the errors are",
         "Experiment 1, exploratory. An episode can count under more than one error type."),
    ],
}


def _figure(stem: str, title: str, caption: str) -> list[str]:
    return [f"#### {title}", "", f"![{caption}](figures/{stem}-light.svg){{.light-content}}",
            f"![{caption}](figures/{stem}-dark.svg){{.dark-content}}", "",
            "::: {.callout-note collapse=\"true\" title=\"Table view\"}",
            f"{{{{< include figures/{stem}.md >}}}}", ":::", ""]


def results_section(made: list[str], groups: dict[str, list[Run]]) -> str:
    """The Results section the case study includes; written from whatever figures exist."""
    runs = [r for rs in groups.values() for r in rs]
    commits = sorted({r.config.get("git_commit", "?") for r in runs})
    parts = ["<!-- Generated by `python -m evals.report`; do not edit by hand. -->", "",
             f"Runs: {len({r.path for r in runs})}, at commit(s) {', '.join(f'`{c}`' for c in commits)}.", ""]
    degraded = sorted({run_label(r) for r in runs if r.summary.get("degraded")})
    parts += [f"Degraded arms (more than the registered share of episodes never completed): "
              f"{', '.join(degraded) if degraded else 'none'}.", ""]
    if "confirmatory" in made:
        parts += ["### Confirmatory tests", "", "The pre-registered tests, decided by the rules written before any "
                  "test-split data.", "", "{{< include figures/confirmatory.md >}}", ""]
    parts += [line for stem, title, cap in FIGURES["confirmatory"] if stem in made
              for line in _figure(stem, title, cap)]
    secondary = [f for f in FIGURES["secondary"] if f[0] in made]
    if secondary or {"sensitivity-h1", "secondary"} & set(made):
        parts += ["### Secondary outcomes", "", "Pre-specified, with 95% intervals and no decisions.", ""]
        if "sensitivity-h1" in made:
            parts += ["{{< include figures/sensitivity-h1.md >}}", ""]
        parts += [line for f in secondary for line in _figure(*f)]
        if "secondary" in made:
            parts += ["::: {.callout-note collapse=\"true\" title=\"S1–S7 in full\"}",
                      "{{< include figures/secondary.md >}}", ":::", ""]
    exploratory = [f for f in FIGURES["exploratory"] if f[0] in made]
    if exploratory or "exploratory-failures" in made:
        parts += ["### Exploratory", "", "Not pre-registered: description only.", ""]
        parts += [line for f in exploratory for line in _figure(*f)]
        if "exploratory-failures" in made:
            parts += ["{{< include figures/exploratory-failures.md >}}", ""]
    return "\n".join(parts) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", type=Path, default=ROOT / "results")
    ap.add_argument("--runs", nargs="*", type=Path, help="run folders to treat as experiment 1 (instead of the index)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--split", default="test", choices=["dev", "test"])
    ap.add_argument("--gpu-usd-per-hour", type=float, default=GPU_USD_PER_HOUR)
    args = ap.parse_args()
    if args.runs:
        groups = {"1-models": [load(p) for p in args.runs]}
    elif index_path(args.results, args.split):
        groups = from_index(args.results, args.split)
    else:
        raise SystemExit(f"no results/experiments-{args.split}.json yet; run `python -m evals.experiments --run` "
                         "or pass --runs")
    made = build(groups, args.out, args.gpu_usd_per_hour,
                 results=args.results if args.split == "test" and not args.runs else None)
    print("wrote", ", ".join(made), "to", args.out)


if __name__ == "__main__":
    main()
