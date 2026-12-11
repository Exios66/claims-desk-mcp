"""The pre-registered numbers (evals/prereg.yaml) and model roster (evals/models.yaml).

    from evals.registry import prereg, roster
    prereg("statistics.n_boot")          # 2000
    roster().get("qwen/qwen3.7-flash")   # ModelEntry(...)
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "evals" / "prereg.yaml"
MODELS = ROOT / "evals" / "models.yaml"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@cache
def _prereg() -> dict[str, Any]:
    return yaml.safe_load(PREREG.read_text())


def prereg_leaves() -> dict[str, dict[str, Any]]:
    """Every registered number as {"section.name": {"value": ..., "reason": ...}}."""
    return {f"{section}.{name}": leaf for section, entries in _prereg().items() for name, leaf in entries.items()}


def prereg(key: str) -> Any:
    try:
        return prereg_leaves()[key]["value"]
    except KeyError:
        raise KeyError(f"{key} is not in evals/prereg.yaml") from None


@dataclass(frozen=True)
class ModelEntry:
    id: str
    label: str
    role: str
    ablation: bool
    endpoint: str
    provider_name: str
    quantization: str
    temperature: float | None
    price_input: float
    price_output: float
    price_cache_read: float | None
    reason: str
    canonical_slug: str | None = None


@dataclass(frozen=True)
class Roster:
    base_url: str
    reference: str
    models: tuple[ModelEntry, ...]
    c1_drop_order: tuple[str, ...]
    c1_dropped: tuple[str, ...] = ()

    def get(self, model_id: str) -> ModelEntry | None:
        return next((m for m in self.models if m.id == model_id), None)

    @property
    def ids(self) -> list[str]:
        return [m.id for m in self.models]

    @property
    def active_ids(self) -> list[str]:
        """The roster minus any model dropped by calibration rule C1 (logged in the plan)."""
        return [m.id for m in self.models if m.id not in self.c1_dropped]

    @property
    def ablation_ids(self) -> list[str]:
        return [m.id for m in self.models if m.ablation]


@cache
def roster() -> Roster:
    raw = yaml.safe_load(MODELS.read_text())
    models = tuple(
        ModelEntry(id=m["id"], label=m["label"], role=m["role"], ablation=bool(m["ablation"]), endpoint=m["endpoint"],
                   provider_name=m["provider_name"], quantization=m["quantization"], temperature=m["temperature"],
                   price_input=m["price"]["input"], price_output=m["price"]["output"],
                   price_cache_read=m["price"].get("cache_read"), reason=m["reason"],
                   canonical_slug=m.get("canonical_slug"))
        for m in raw["models"])
    return Roster(base_url=raw["base_url"], reference=raw["reference"], models=models,
                  c1_drop_order=tuple(raw.get("c1_drop_order", [])), c1_dropped=tuple(raw.get("c1_dropped") or []))
