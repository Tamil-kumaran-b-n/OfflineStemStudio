from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

KNOWN_STEMS = ("vocals", "drums", "bass", "guitar", "piano", "instrumental", "other")
STEM_ORDER = {key: i for i, key in enumerate(KNOWN_STEMS)}
AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".opus", ".aac"}

# Matches "<track_title>_<stem>.<ext>" (case-insensitive)
_SUFFIX_RE = re.compile(
    r"^(?P<title>.+)_(?P<stem>vocals|drums|bass|guitar|piano|instrumental|other)$",
    re.IGNORECASE,
)

# Looser match inside a single dedicated track folder (handles renamed files like "Track(MP3_320K)guitar.mp3")
_LOOSE_STEM_RE = re.compile(
    r"(?:^|[_\-\s\)\]])(?P<stem>vocals|drums|bass|guitar|piano|instrumental|other)$",
    re.IGNORECASE,
)


def default_app_data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
    return base / "OfflineStemStudio"


def _order_stems(stems: dict[str, str]) -> dict[str, str]:
    keys = sorted(stems.keys(), key=lambda k: (STEM_ORDER.get(k, 99), k))
    return {k: stems[k] for k in keys}


def _clean_title_from_folder(folder_name: str) -> str:
    """Strip legacy v1 hash suffixes like '_64398' if present."""
    return re.sub(r"_\d{4,6}$", "", folder_name).strip() or folder_name


def _detect_format(stems: dict[str, str]) -> str:
    for p in stems.values():
        ext = Path(p).suffix.lstrip(".").lower()
        if ext:
            return ext
    return "wav"


def _latest_mtime(stems: dict[str, str]) -> float:
    best = 0.0
    for p_str in stems.values():
        try:
            mt = Path(p_str).stat().st_mtime
            if mt > best:
                best = mt
        except OSError:
            pass
    return best or time.time()


def _normalize_record(rec: dict[str, Any]) -> dict[str, Any] | None:
    stems_raw = rec.get("stems")
    if not isinstance(stems_raw, dict):
        return None
    valid_stems: dict[str, str] = {}
    for k, v in stems_raw.items():
        if not isinstance(v, str) or not v.strip():
            continue
        p = Path(v)
        if p.is_file():
            valid_stems[k.lower()] = str(p)
    if len(valid_stems) < 2:
        return None

    # Self-heal renamed stem files inside a dedicated track subfolder (e.g. missing underscore)
    if valid_stems:
        first_p = Path(next(iter(valid_stems.values())))
        track_dir = first_p.parent
        parent_name_low = track_dir.name.lower()
        if track_dir.is_dir() and parent_name_low not in ("library", "separated stems"):
            try:
                for cand in sorted(track_dir.iterdir()):
                    if not cand.is_file() or cand.suffix.lower() not in AUDIO_EXTS:
                        continue
                    stem_name = cand.stem.lower()
                    if stem_name.endswith("_clean"):
                        continue
                    m = _LOOSE_STEM_RE.search(stem_name)
                    if m:
                        sk = m.group("stem").lower()
                        if sk not in valid_stems:
                            valid_stems[sk] = str(cand)
            except OSError:
                pass

    ordered = _order_stems(valid_stems)
    first_path = Path(next(iter(ordered.values())))
    out_dir = str(rec.get("output_dir") or first_path.parent)
    title = str(rec.get("title") or _clean_title_from_folder(first_path.parent.name)).strip()
    fmt = str(rec.get("format") or _detect_format(ordered)).lower()
    created_at = float(rec.get("created_at") or _latest_mtime(ordered))
    mode = str(rec.get("mode") or "")
    if not mode:
        if len(ordered) >= 6 or "guitar" in ordered or "piano" in ordered:
            mode = "6stem"
        elif "instrumental" in ordered or len(ordered) == 2:
            mode = "2stem"
        else:
            mode = "4stem"

    return {
        "id": str(rec.get("id") or f"{first_path.parent.name}::{title}"),
        "title": title,
        "stems": ordered,
        "output_dir": out_dir,
        "format": fmt,
        "mode": mode,
        "model": str(rec.get("model") or ""),
        "created_at": created_at,
        "samplerate": int(rec.get("samplerate") or 44100),
    }


def _scan_stem_folder(folder: Path) -> list[dict[str, Any]]:
    """Recover tracks stored inside a single folder.

    Supports both:
      - Flat per-track folders (e.g. vocals.wav, drums.wav, bass.wav, other.wav)
      - Prefixed stem files (e.g. TrackName_vocals.mp3, TrackName_drums.mp3, ...)
    """
    if not folder.is_dir():
        return []

    audio_files = [
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in AUDIO_EXTS
    ]
    if not audio_files:
        return []

    # 1. Exact bare stem names (legacy v1 library layout: vocals.wav, drums.wav, ...)
    exact_stems: dict[str, str] = {}
    for p in audio_files:
        stem_lower = p.stem.lower()
        if stem_lower in KNOWN_STEMS:
            exact_stems[stem_lower] = str(p)

    # 2. Prefixed stem names (v2 output layout: "<title>_<stem>.<ext>")
    grouped: dict[str, dict[str, str]] = {}
    for p in audio_files:
        m = _SUFFIX_RE.match(p.stem)
        if m:
            raw_title = m.group("title").strip()
            stem_key = m.group("stem").lower()
            grouped.setdefault(raw_title, {})[stem_key] = str(p)

    discovered: list[dict[str, Any]] = []
    if len(exact_stems) >= 2:
        ordered = _order_stems(exact_stems)
        rec = _normalize_record(
            {
                "id": folder.name,
                "title": _clean_title_from_folder(folder.name),
                "stems": ordered,
                "output_dir": str(folder),
                "format": _detect_format(ordered),
                "created_at": _latest_mtime(ordered),
            }
        )
        if rec:
            discovered.append(rec)

    for raw_title, stem_map in grouped.items():
        if len(stem_map) >= 2:
            ordered = _order_stems(stem_map)
            rec = _normalize_record(
                {
                    "id": f"{folder.name}::{raw_title}",
                    "title": raw_title,
                    "stems": ordered,
                    "output_dir": str(folder),
                    "format": _detect_format(ordered),
                    "created_at": _latest_mtime(ordered),
                }
            )
            if rec:
                discovered.append(rec)

    return discovered


class LibraryStore:
    """Persistent library backed by songs.json with automatic disk reconciliation."""

    def __init__(self, app_data: Path | None = None):
        self.app_data = app_data or default_app_data_dir()
        self.library_dir = self.app_data / "library"
        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.app_data / "songs.json"

    def _read_raw_index(self) -> list[dict[str, Any]]:
        if not self.index_path.is_file():
            return []
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def save_songs(self, songs: list[dict[str, Any]]) -> None:
        payload = json.dumps(songs, indent=2, ensure_ascii=False)
        try:
            self.app_data.mkdir(parents=True, exist_ok=True)
            self.index_path.write_text(payload, encoding="utf-8")
        except PermissionError:
            # Portable/restricted fallback next to the app
            try:
                from core.env import APP_ROOT

                (APP_ROOT / "songs.json").write_text(payload, encoding="utf-8")
            except Exception:
                pass
        except Exception:
            pass

    @staticmethod
    def _dedup_key(rec: dict[str, Any]) -> str:
        # Uniquely identify a track by normalized sorted stem paths
        paths = sorted(str(Path(p).resolve()).lower() for p in rec.get("stems", {}).values())
        return "|".join(paths)

    def load_and_reconcile(self, extra_roots: list[Path] | None = None) -> list[dict[str, Any]]:
        """Load songs.json, keep valid records, and recover any stem folders on disk.

        Scans:
          1. %LOCALAPPDATA%/OfflineStemStudio/library/ (v1 legacy tracks)
          2. Any extra output directories (e.g., config['output_dir'] like Separated Stems)
        """
        raw = self._read_raw_index()
        merged: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        changed = False

        # Preserve valid indexed entries first
        for item in raw:
            norm = _normalize_record(item) if isinstance(item, dict) else None
            if norm is None:
                changed = True
                continue
            dk = self._dedup_key(norm)
            if dk not in seen_keys:
                seen_keys.add(dk)
                merged.append(norm)
            else:
                changed = True

        # Reconcile/recover from disk directories
        scan_roots: list[Path] = [self.library_dir]
        if extra_roots:
            for r in extra_roots:
                if r and r not in scan_roots:
                    scan_roots.append(r)

        for root in scan_roots:
            if not root.is_dir():
                continue
            # Scan root directly (when "Create subfolder per track" is unchecked)
            for rec in _scan_stem_folder(root):
                dk = self._dedup_key(rec)
                if dk not in seen_keys:
                    seen_keys.add(dk)
                    merged.append(rec)
                    changed = True
            # Scan direct child folders (standard layout)
            try:
                children = sorted(root.iterdir())
            except OSError:
                continue
            for child in children:
                if not child.is_dir():
                    continue
                for rec in _scan_stem_folder(child):
                    dk = self._dedup_key(rec)
                    if dk not in seen_keys:
                        seen_keys.add(dk)
                        merged.append(rec)
                        changed = True

        # Sort newest first so freshly split tracks always appear at the top
        merged.sort(key=lambda r: float(r.get("created_at") or 0.0), reverse=True)

        if changed or len(merged) != len(raw):
            self.save_songs(merged)
        return merged

    def upsert_song(self, record: dict[str, Any], extra_roots: list[Path] | None = None) -> dict[str, Any]:
        """Insert or update a newly completed track and persist songs.json."""
        enriched = dict(record)
        enriched.setdefault("created_at", time.time())
        norm = _normalize_record(enriched)
        if norm is None:
            raise ValueError("Cannot save track to library: missing stem files.")

        songs = self.load_and_reconcile(extra_roots)
        new_key = self._dedup_key(norm)
        updated = [s for s in songs if self._dedup_key(s) != new_key]
        updated.insert(0, norm)
        self.save_songs(updated)
        return norm

    def remove_song(self, record: dict[str, Any]) -> list[dict[str, Any]]:
        """Remove a track entry from songs.json without deleting audio files on disk."""
        target_key = self._dedup_key(record)
        songs = self._read_raw_index()
        kept: list[dict[str, Any]] = []
        for s in songs:
            norm = _normalize_record(s) if isinstance(s, dict) else None
            if norm and self._dedup_key(norm) != target_key:
                kept.append(norm)
        self.save_songs(kept)
        return kept
