from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor


@dataclass(frozen=True)
class StemMeta:
    key: str
    label: str
    color: str
    icon_name: str


STEM_CATALOG: dict[str, StemMeta] = {
    "vocals": StemMeta("vocals", "Vocals", "#22d3ee", "vocals"),
    "instrumental": StemMeta("instrumental", "Instrumental", "#38bdf8", "other"),
    "drums": StemMeta("drums", "Drums", "#f59e0b", "drums"),
    "bass": StemMeta("bass", "Bass", "#a78bfa", "bass"),
    "guitar": StemMeta("guitar", "Guitar", "#34d399", "guitar"),
    "piano": StemMeta("piano", "Piano", "#fb7185", "piano"),
    "other": StemMeta("other", "Other", "#60a5fa", "other"),
}

MODE_OPTIONS = [
    ("2stem", "2-Stem", "Vocals + Instrumental"),
    ("4stem", "4-Stem", "Vocals, Drums, Bass, Other"),
    ("6stem", "6-Stem", "Vocals, Drums, Bass, Guitar, Piano, Other"),
]

PRESET_OPTIONS = {
    "ultra": {
        "label": "Ultra",
        "detail": "shifts=2, overlap=0.5 • Lowest bleed (slowest)",
        "shifts": 2,
        "overlap": 0.5,
        "segment": None,
    },
    "quality": {
        "label": "Quality",
        "detail": "shifts=2 • Best fidelity",
        "shifts": 2,
        "overlap": 0.25,
        "segment": None,
    },
    "balanced": {
        "label": "Balanced",
        "detail": "shifts=1 • Great speed & quality",
        "shifts": 1,
        "overlap": 0.25,
        "segment": None,
    },
    "fast": {
        "label": "Fast / Low RAM",
        "detail": "shifts=0 • Smaller chunks",
        "shifts": 0,
        "overlap": 0.1,
        "segment": 5.0,
    },
}

FORMAT_OPTIONS = [
    ("wav", "WAV (Lossless)"),
    ("mp3", "MP3 (320 kbps)"),
    ("flac", "FLAC (Compressed Lossless)"),
]


def get_stem_color(stem_key: str) -> QColor:
    meta = STEM_CATALOG.get(stem_key)
    return QColor(meta.color if meta else "#22d3ee")


def get_stem_label(stem_key: str) -> str:
    meta = STEM_CATALOG.get(stem_key)
    return meta.label if meta else stem_key.title()
