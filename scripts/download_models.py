"""One-time ONLINE setup helper to download Meta Demucs models into ./models/.

Downloads portable flat folders (no symlinks) directly into:
  ./models/htdemucs/
  ./models/htdemucs_ft/
  ./models/htdemucs_6s/

Run this ONCE while connected to the internet (via download_models_once.bat).
The main desktop app runs 100% offline and never calls this script.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"

TARGETS = [
    ("htdemucs", "adefossez/HTDemucs", "htdemucs.yaml"),
    ("htdemucs_ft", "adefossez/HTDemucs-ft", "htdemucs_ft.yaml"),
    ("htdemucs_6s", "adefossez/HTDemucs-6s", "htdemucs_6s.yaml"),
]


def _copy_from_local_hf_cache(model_name: str, repo_id: str, yaml_name: str, dest: Path) -> bool:
    """If the model already exists in the user's HF cache, copy it without downloading."""
    cache_dir = Path.home() / ".cache" / "huggingface" / "hub" / f"models--{repo_id.replace('/', '--')}" / "snapshots"
    if not cache_dir.is_dir():
        return False
    for snap in sorted(cache_dir.iterdir(), reverse=True):
        yf = snap / yaml_name
        if not yf.is_file():
            continue
        bag = yaml.safe_load(yf.read_text(encoding="utf-8")) or {}
        sigs = bag.get("models", [])
        if sigs and all((snap / f"{sig}.safetensors").is_file() for sig in sigs):
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(yf, dest / yaml_name)
            for sig in sigs:
                shutil.copy2(snap / f"{sig}.safetensors", dest / f"{sig}.safetensors")
            print(f"  [COPIED FROM LOCAL CACHE] {model_name} -> {dest}")
            return True
    return False


def _download_model(model_name: str, repo_id: str, yaml_name: str) -> bool:
    dest = MODELS_DIR / model_name
    if (dest / yaml_name).is_file():
        try:
            bag = yaml.safe_load((dest / yaml_name).read_text(encoding="utf-8")) or {}
            sigs = bag.get("models", [])
            if sigs and all((dest / f"{sig}.safetensors").is_file() for sig in sigs):
                size_mb = sum((dest / f"{sig}.safetensors").stat().st_size for sig in sigs) / (1024 * 1024)
                print(f"[OK] {model_name} already present locally ({size_mb:.1f} MB).")
                return True
        except Exception:
            pass

    print(f"\n[*] Preparing {model_name} ({repo_id})...")
    if _copy_from_local_hf_cache(model_name, repo_id, yaml_name, dest):
        return True

    from huggingface_hub import hf_hub_download

    dest.mkdir(parents=True, exist_ok=True)
    try:
        yaml_file = Path(hf_hub_download(repo_id=repo_id, filename=yaml_name))
        shutil.copy2(yaml_file, dest / yaml_name)
        bag = yaml.safe_load((dest / yaml_name).read_text(encoding="utf-8")) or {}
        sigs = list(bag.get("models", []))
        total_bytes = 0
        for idx, sig in enumerate(sigs, start=1):
            fname = f"{sig}.safetensors"
            print(f"  Downloading {fname} ({idx}/{len(sigs)})...")
            src = Path(hf_hub_download(repo_id=repo_id, filename=fname))
            dst = dest / fname
            shutil.copy2(src, dst)
            total_bytes += dst.stat().st_size
        print(f"[OK] {model_name} ready ({total_bytes / (1024 * 1024):.1f} MB) -> {dest}")
        return True
    except Exception as exc:
        print(f"[ERROR] Failed to download {model_name}: {exc}")
        return False


def main() -> int:
    print("=" * 64)
    print("  Offline Stem Studio — One-Time Model Downloader")
    print(f"  Target folder: {MODELS_DIR}")
    print("=" * 64)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    requested = set(sys.argv[1:])
    ok_all = True
    for name, repo_id, yaml_name in TARGETS:
        if requested and name not in requested:
            continue
        if not _download_model(name, repo_id, yaml_name):
            ok_all = False

    print("\n" + "=" * 64)
    if ok_all:
        print("All requested models are ready for 100% offline use!")
        print(f"Copy '{MODELS_DIR}' alongside your app on any offline Windows PC.")
        return 0
    print("One or more models failed to download. Check your internet connection and retry.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
