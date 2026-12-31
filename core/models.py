from __future__ import annotations

import gc
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from core.env import MODELS_DIR


@dataclass(frozen=True)
class ModelSpec:
    name: str
    display_name: str
    tag: str
    description: str
    hf_repo_dir: str
    stems: tuple[str, ...]
    signatures: tuple[str, ...]
    approx_size_mb: int


MODEL_SPECS: dict[str, ModelSpec] = {
    "htdemucs": ModelSpec(
        name="htdemucs",
        display_name="HTDemucs",
        tag="Balanced • 4 Stems",
        description="Fast, clean separation for Vocals, Drums, Bass, and Other.",
        hf_repo_dir="models--adefossez--HTDemucs",
        stems=("drums", "bass", "other", "vocals"),
        signatures=("955717e8",),
        approx_size_mb=80,
    ),
    "htdemucs_ft": ModelSpec(
        name="htdemucs_ft",
        display_name="HTDemucs Fine-Tuned",
        tag="Best Quality • Slower",
        description="4-model ensemble tuned per stem for studio-grade separation.",
        hf_repo_dir="models--adefossez--HTDemucs-ft",
        stems=("drums", "bass", "other", "vocals"),
        signatures=("f7e0c4bc", "d12395a8", "92cfc3b6", "04573f0d"),
        approx_size_mb=320,
    ),
    "htdemucs_6s": ModelSpec(
        name="htdemucs_6s",
        display_name="HTDemucs 6-Stem",
        tag="6 Stems • Guitar & Piano",
        description="Extracts Vocals, Drums, Bass, Guitar, Piano, and Other.",
        hf_repo_dir="models--adefossez--HTDemucs-6s",
        stems=("drums", "bass", "other", "vocals", "guitar", "piano"),
        signatures=("5c90dfd2",),
        approx_size_mb=80,
    ),
}


@dataclass(frozen=True)
class LocalModelInfo:
    spec: ModelSpec
    available: bool
    format_kind: str  # "safetensors" | "torch" | "missing"
    base_dir: Path | None
    yaml_path: Path | None
    weight_files: tuple[Path, ...]
    missing_files: tuple[str, ...]
    total_size_mb: float


def _check_safetensors_dir(folder: Path, spec: ModelSpec) -> LocalModelInfo | None:
    yaml_path = folder / f"{spec.name}.yaml"
    if not yaml_path.is_file():
        return None
    try:
        bag = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        sigs = list(bag.get("models", spec.signatures))
    except Exception:
        return None

    found: list[Path] = []
    missing: list[str] = []
    total_bytes = 0
    for sig in sigs:
        sf_path = folder / f"{sig}.safetensors"
        if sf_path.is_file() and sf_path.stat().st_size > 1024:
            found.append(sf_path)
            total_bytes += sf_path.stat().st_size
        else:
            missing.append(f"{sig}.safetensors")

    return LocalModelInfo(
        spec=spec,
        available=len(missing) == 0 and len(found) > 0,
        format_kind="safetensors",
        base_dir=folder,
        yaml_path=yaml_path,
        weight_files=tuple(found),
        missing_files=tuple(missing),
        total_size_mb=round(total_bytes / (1024 * 1024), 1),
    )


def _check_legacy_torch_dir(folder: Path, spec: ModelSpec) -> LocalModelInfo | None:
    yaml_path = folder / f"{spec.name}.yaml"
    if not yaml_path.is_file():
        return None
    try:
        bag = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        sigs = list(bag.get("models", spec.signatures))
    except Exception:
        return None

    found: list[Path] = []
    missing: list[str] = []
    total_bytes = 0
    for sig in sigs:
        matches = [
            p for p in folder.glob(f"{sig}*.th")
            if p.is_file() and p.stat().st_size > 1024
        ]
        if matches:
            chosen = matches[0]
            found.append(chosen)
            total_bytes += chosen.stat().st_size
        else:
            missing.append(f"{sig}-*.th")

    if not found and not yaml_path.is_file():
        return None
    return LocalModelInfo(
        spec=spec,
        available=len(missing) == 0 and len(found) > 0,
        format_kind="torch",
        base_dir=folder,
        yaml_path=yaml_path,
        weight_files=tuple(found),
        missing_files=tuple(missing),
        total_size_mb=round(total_bytes / (1024 * 1024), 1),
    )


def inspect_local_model(name: str, models_dir: Path | None = None) -> LocalModelInfo:
    """Strictly inspect local ./models/ directory for a Demucs model without network access.

    Checks three supported local layouts:
      1. ./models/<name>/<name>.yaml + <sig>.safetensors   (preferred Demucs 4.1 flat layout)
      2. ./models/hub/models--adefossez--<repo>/snapshots/<rev>/...  (HF cache layout)
      3. ./models/<name>.yaml + <sig>-<hash>.th            (legacy PyTorch checkpoint layout)
    """
    root = models_dir or MODELS_DIR
    spec = MODEL_SPECS[name]
    partial_candidate: LocalModelInfo | None = None

    # 1. Flat safetensors folder: ./models/<name>/
    flat_dir = root / spec.name
    if flat_dir.is_dir():
        info = _check_safetensors_dir(flat_dir, spec)
        if info and info.available:
            return info
        if info:
            partial_candidate = info

    # 2. HuggingFace hub cache layout: ./models/hub/models--adefossez--<repo>/snapshots/<rev>/
    for hub_root in (root / "hub", root / "hf" / "hub"):
        snapshots_dir = hub_root / spec.hf_repo_dir / "snapshots"
        if snapshots_dir.is_dir():
            for snap in sorted(snapshots_dir.iterdir(), reverse=True):
                if snap.is_dir():
                    info = _check_safetensors_dir(snap, spec)
                    if info and info.available:
                        return info
                    if info and partial_candidate is None:
                        partial_candidate = info

    # 3. Legacy .yaml + .th layout in ./models/ or ./models/hub/checkpoints/
    for legacy_dir in (root, root / "hub" / "checkpoints", flat_dir):
        if legacy_dir.is_dir():
            info = _check_legacy_torch_dir(legacy_dir, spec)
            if info and info.available:
                return info
            if info and partial_candidate is None:
                partial_candidate = info

    if partial_candidate is not None:
        return partial_candidate

    expected_files = (f"{spec.name}/{spec.name}.yaml",) + tuple(
        f"{spec.name}/{sig}.safetensors" for sig in spec.signatures
    )
    return LocalModelInfo(
        spec=spec,
        available=False,
        format_kind="missing",
        base_dir=flat_dir,
        yaml_path=None,
        weight_files=(),
        missing_files=expected_files,
        total_size_mb=0.0,
    )


def discover_local_models(models_dir: Path | None = None) -> dict[str, LocalModelInfo]:
    """Return status for all known Demucs models using local disk only."""
    return {name: inspect_local_model(name, models_dir) for name in MODEL_SPECS}


def format_missing_model_message(info: LocalModelInfo, models_dir: Path | None = None) -> str:
    """Build a crisp, actionable offline error message naming the missing files."""
    root = models_dir or MODELS_DIR
    missing_list = "\n".join(f"  • {f}" for f in info.missing_files)
    return (
        f"Model '{info.spec.name}' ({info.spec.display_name}) is not available locally.\n\n"
        f"Expected directory:\n  {root / info.spec.name}\n\n"
        f"Missing file(s):\n{missing_list}\n\n"
        "This app runs 100% offline and will never download models at runtime.\n"
        "Run 'download_models_once.bat' on an internet-connected PC, then copy the "
        "'models' folder here."
    )


def load_local_demucs_model(info: LocalModelInfo) -> Any:
    """Load a verified local Demucs model strictly from disk.

    NEVER triggers any HTTP/HuggingFace/AWS download.
    """
    if not info.available or info.base_dir is None or info.yaml_path is None:
        raise FileNotFoundError(format_missing_model_message(info))

    from demucs.apply import BagOfModels

    bag = yaml.safe_load(info.yaml_path.read_text(encoding="utf-8"))
    if info.format_kind == "safetensors":
        from demucs.hf import load_safetensors_model

        models = []
        for sig in bag["models"]:
            sf_path = info.base_dir / f"{sig}.safetensors"
            if not sf_path.is_file():
                raise FileNotFoundError(
                    f"Missing weight file: {sf_path}\n\n" + format_missing_model_message(info)
                )
            models.append(load_safetensors_model(sf_path))
        model = BagOfModels(models, bag.get("weights"), bag.get("segment"))
    elif info.format_kind == "torch":
        from demucs.repo import LocalRepo

        local_repo = LocalRepo(info.base_dir)
        models = [local_repo.get_model(sig) for sig in bag["models"]]
        model = BagOfModels(models, bag.get("weights"), bag.get("segment"))
    else:
        raise FileNotFoundError(format_missing_model_message(info))

    model.eval()
    return model


class ModelCache:
    """Keeps the most recently used Demucs model resident in memory for batch jobs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._name: str | None = None
        self._device: str | None = None
        self._model: Any = None
        self._info: LocalModelInfo | None = None

    def get(self, name: str, device: str, log_cb=None) -> tuple[Any, LocalModelInfo, bool]:
        info = inspect_local_model(name)
        if not info.available:
            raise FileNotFoundError(format_missing_model_message(info))

        with self._lock:
            if self._model is not None and self._name == name and self._device == device:
                if log_cb:
                    log_cb(f"Using cached model '{name}' from memory.")
                return self._model, self._info or info, True

            # Free previous model before loading a new one
            if self._model is not None:
                if log_cb:
                    log_cb(f"Unloading previous model '{self._name}' from memory...")
                self._clear_unlocked()

            if log_cb:
                log_cb(f"Loading '{name}' ({info.format_kind}, {info.total_size_mb:.1f} MB) from {info.base_dir}...")
            model = load_local_demucs_model(info)
            self._model = model
            self._name = name
            self._device = device
            self._info = info
            return model, info, False

    def clear(self) -> None:
        with self._lock:
            self._clear_unlocked()

    def _clear_unlocked(self) -> None:
        self._model = None
        self._name = None
        self._device = None
        self._info = None
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass
