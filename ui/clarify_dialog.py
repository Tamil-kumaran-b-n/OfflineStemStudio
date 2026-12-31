from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from audio.clarify import (
    CLARIFY_PRESETS,
    ClarifySettings,
    default_preset_for_stem,
    process_clarify,
)
from core.constants import get_stem_label


class _ClarifyWorker(QThread):
    finished_audio = Signal(object)  # np.ndarray
    failed = Signal(str)

    def __init__(self, audio: np.ndarray, sr: int, settings: ClarifySettings, parent=None):
        super().__init__(parent)
        self.audio = audio
        self.sr = sr
        self.settings = settings

    def run(self) -> None:
        try:
            cleaned = process_clarify(self.audio, self.sr, self.settings)
            self.finished_audio.emit(cleaned)
        except Exception as exc:
            self.failed.emit(str(exc))


def _save_cleaned_audio(audio: np.ndarray, sr: int, out_path: Path) -> None:
    """Save cleaned float32 (frames, channels) array offline in WAV/MP3/FLAC."""
    suffix = out_path.suffix.lower()
    if suffix == ".mp3":
        import lameenc

        pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2")
        enc = lameenc.Encoder()
        enc.set_bit_rate(320)
        enc.set_in_sample_rate(sr)
        enc.set_channels(audio.shape[1])
        enc.set_quality(2)
        enc.silence()
        data = enc.encode(pcm.tobytes()) + enc.flush()
        out_path.write_bytes(data)
        return

    import soundfile as sf

    fmt = "FLAC" if suffix == ".flac" else "WAV"
    sf.write(str(out_path), np.clip(audio, -1.0, 1.0), sr, format=fmt, subtype="PCM_16")


class ClarifyDialog(QDialog):
    """Non-destructive offline DSP dialog to reduce synth/pad bleed and sharpen a stem."""

    preview_applied = Signal(str, object)  # stem_key, np.ndarray
    preview_reverted = Signal(str)         # stem_key

    def __init__(
        self,
        stem_key: str,
        orig_audio: np.ndarray,
        sample_rate: int,
        source_path: str,
        is_modified: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.stem_key = stem_key
        self.orig_audio = orig_audio
        self.sample_rate = sample_rate
        self.source_path = source_path
        self.last_cleaned: np.ndarray | None = None
        self._worker: _ClarifyWorker | None = None

        label = get_stem_label(stem_key)
        self.setWindowTitle(f"Clarify & De-Bleed — {label}")
        self.setModal(True)
        self.resize(470, 440)
        self.setMinimumWidth(430)

        self._build_ui(label, is_modified)
        preset_key = default_preset_for_stem(stem_key)
        idx = self.preset_combo.findData(preset_key)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        self._apply_preset(preset_key)

    def _build_ui(self, label: str, is_modified: bool) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        title = QLabel(f"Clarify {label} (Offline De-Bleed)")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")
        root.addWidget(title)

        note = QLabel(
            "Reduces steady synth pads, low-end rumble, airy fizz, and quiet bleed "
            "using zero-phase EQ + spectral masking. Non-destructive — your original "
            "file is never overwritten."
        )
        note.setWordWrap(True)
        note.setObjectName("mutedText")
        root.addWidget(note)

        # Preset row
        p_row = QHBoxLayout()
        p_lbl = QLabel("Preset")
        p_lbl.setFixedWidth(56)
        p_lbl.setObjectName("mutedText")
        p_row.addWidget(p_lbl)
        self.preset_combo = QComboBox()
        for key, (name, _cfg) in CLARIFY_PRESETS.items():
            self.preset_combo.addItem(name, key)
        self.preset_combo.currentIndexChanged.connect(
            lambda: self._apply_preset(self.preset_combo.currentData())
        )
        p_row.addWidget(self.preset_combo, 1)
        root.addLayout(p_row)

        # Controls card
        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(10)

        self.hp_slider, self.hp_lbl = self._add_slider(cl, "High-Pass (cuts rumble)", 0, 250, 95, lambda v: "Off" if v == 0 else f"{v} Hz")
        self.lp_slider, self.lp_lbl = self._add_slider(cl, "Low-Pass (cuts synth fizz)", 1000, 16000, 6800, lambda v: f"{v/1000:.1f} kHz")
        self.eq_slider, self.eq_lbl = self._add_slider(cl, "Presence Boost (~2.3 kHz)", -40, 60, 30, lambda v: f"{v/10:+.1f} dB")
        self.pad_slider, self.pad_lbl = self._add_slider(cl, "Synth Pad Reduction", 0, 100, 55, lambda v: f"{v}%")
        self.gate_slider, self.gate_lbl = self._add_slider(cl, "Soft Bleed Gate", 0, 100, 30, lambda v: f"{v}%")
        root.addWidget(card)

        self.status_lbl = QLabel(
            "Currently previewing cleaned version." if is_modified else "Original stem loaded."
        )
        self.status_lbl.setObjectName("mutedText")
        root.addWidget(self.status_lbl)

        # Action buttons
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.revert_btn = QPushButton("Revert Original")
        self.revert_btn.setEnabled(is_modified)
        self.revert_btn.clicked.connect(self._on_revert)
        row1.addWidget(self.revert_btn)

        self.save_btn = QPushButton("Save Cleaned Copy...")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self._on_save_copy)
        row1.addWidget(self.save_btn)

        row1.addStretch()

        self.apply_btn = QPushButton("Apply Preview")
        self.apply_btn.setObjectName("primaryBtn")
        self.apply_btn.setMinimumWidth(128)
        self.apply_btn.clicked.connect(self._on_apply)
        row1.addWidget(self.apply_btn)
        root.addLayout(row1)

        tip = QLabel(
            "Tip: If a synth lead plays at the exact same pitch & timing as the guitar, "
            "try re-splitting with the 'Ultra' preset (overlap=0.5) for cleaner separation."
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("font-size: 11px; color: #64748b;")
        root.addWidget(tip)

    def _add_slider(self, parent_layout: QVBoxLayout, label: str, lo: int, hi: int, val: int, fmt):
        row = QVBoxLayout()
        row.setSpacing(2)
        hdr = QHBoxLayout()
        name_lbl = QLabel(label)
        name_lbl.setStyleSheet("font-size: 12px; color: #cbd5e1;")
        hdr.addWidget(name_lbl)
        hdr.addStretch()
        val_lbl = QLabel(fmt(val))
        val_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #22d3ee;")
        hdr.addWidget(val_lbl)
        row.addLayout(hdr)

        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(val)
        sl.valueChanged.connect(lambda v, vl=val_lbl, f=fmt: vl.setText(f(v)))
        row.addWidget(sl)
        parent_layout.addLayout(row)
        return sl, val_lbl

    def _apply_preset(self, key: str | None) -> None:
        if not key or key not in CLARIFY_PRESETS:
            return
        _name, s = CLARIFY_PRESETS[key]
        self.hp_slider.setValue(int(s.highpass_hz))
        self.lp_slider.setValue(int(s.lowpass_hz))
        self.eq_slider.setValue(int(round(s.presence_db * 10)))
        self.pad_slider.setValue(int(round(s.pad_reduction * 100)))
        self.gate_slider.setValue(int(round(s.bleed_gate * 100)))

    def _current_settings(self) -> ClarifySettings:
        preset_key = self.preset_combo.currentData()
        base_freq = CLARIFY_PRESETS[preset_key][1].presence_freq_hz if preset_key in CLARIFY_PRESETS else 2300.0
        return ClarifySettings(
            highpass_hz=float(self.hp_slider.value()),
            lowpass_hz=float(self.lp_slider.value()),
            presence_db=float(self.eq_slider.value()) / 10.0,
            presence_freq_hz=base_freq,
            pad_reduction=float(self.pad_slider.value()) / 100.0,
            bleed_gate=float(self.gate_slider.value()) / 100.0,
        )

    def _on_apply(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("Processing...")
        self.status_lbl.setText("Applying offline de-bleed & EQ filter...")

        self._worker = _ClarifyWorker(
            self.orig_audio, self.sample_rate, self._current_settings(), parent=self
        )
        self._worker.finished_audio.connect(self._on_processed)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_processed(self, cleaned: np.ndarray) -> None:
        self.last_cleaned = cleaned
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("Apply Preview")
        self.revert_btn.setEnabled(True)
        self.save_btn.setEnabled(True)
        self.status_lbl.setText("Cleaned preview applied — press Play / Solo to compare!")
        self.preview_applied.emit(self.stem_key, cleaned)

    def _on_failed(self, msg: str) -> None:
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("Apply Preview")
        self.status_lbl.setText("Processing failed.")
        QMessageBox.warning(self, "Clarify Error", msg)

    def _on_revert(self) -> None:
        self.last_cleaned = None
        self.revert_btn.setEnabled(False)
        self.save_btn.setEnabled(False)
        self.status_lbl.setText("Reverted to original stem.")
        self.preview_reverted.emit(self.stem_key)

    def _on_save_copy(self) -> None:
        if self.last_cleaned is None:
            return
        src = Path(self.source_path) if self.source_path else Path.home() / f"{self.stem_key}.wav"
        default_out = src.parent / f"{src.stem}_clean{src.suffix or '.wav'}"
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            "Save Cleaned Stem Copy",
            str(default_out),
            "MP3 Audio (*.mp3);;WAV Audio (*.wav);;FLAC Audio (*.flac)",
        )
        if not chosen:
            return
        try:
            _save_cleaned_audio(self.last_cleaned, self.sample_rate, Path(chosen))
            self.status_lbl.setText(f"Saved cleaned copy: {Path(chosen).name}")
            QMessageBox.information(self, "Saved", f"Cleaned stem saved to:\n{chosen}")
        except Exception as exc:
            QMessageBox.warning(self, "Save Error", str(exc))

    def closeEvent(self, event) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.wait(1500)
        super().closeEvent(event)
