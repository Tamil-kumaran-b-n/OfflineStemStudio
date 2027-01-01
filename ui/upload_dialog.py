from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.constants import FORMAT_OPTIONS, MODE_OPTIONS, PRESET_OPTIONS
from core.env import MODELS_DIR, SUPPORTED_AUDIO_EXTS, save_config
from core.hardware import HardwareInfo
from core.models import MODEL_SPECS, discover_local_models, format_missing_model_message
from ui.widgets import DropZoneWidget
from workers.separation_worker import SeparationJob


class UploadDialog(QWidget):
    """In-app modal panel for picking audio files and configuring Demucs separation."""

    accepted = Signal(object)
    cancelled = Signal()

    def __init__(
        self,
        cfg: dict[str, Any],
        hw: HardwareInfo,
        initial_files: list[Path] | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("uploadModalPanel")
        self.setStyleSheet("QWidget#uploadModalPanel { background: transparent; }")

        self.cfg = cfg
        self.hw = hw
        self.selected_files: list[Path] = []
        self.result_job: SeparationJob | None = None
        self._last_model_name: str | None = None
        self._initializing = True

        self._build_ui()
        self._apply_defaults()
        self._initializing = False

        if initial_files:
            self.add_files(initial_files)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 18)
        root.setSpacing(12)

        hdr = QLabel("Upload Song(s) to Split")
        hdr.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")
        root.addWidget(hdr)

        # Drop zone + file list card
        in_card = QFrame()
        in_card.setObjectName("card")
        ic = QVBoxLayout(in_card)
        ic.setContentsMargins(12, 12, 12, 12)
        ic.setSpacing(8)

        self.drop_zone = DropZoneWidget()
        self.drop_zone.setMinimumHeight(104)
        self.drop_zone.files_dropped.connect(self.add_files)
        self.drop_zone.browse_clicked.connect(self.browse_files)
        ic.addWidget(self.drop_zone)

        list_hdr = QHBoxLayout()
        self.file_count_lbl = QLabel("0 files selected")
        self.file_count_lbl.setObjectName("mutedText")
        list_hdr.addWidget(self.file_count_lbl)
        list_hdr.addStretch()
        rm_btn = QPushButton("Remove Selected")
        rm_btn.setObjectName("ghostBtn")
        rm_btn.clicked.connect(self._remove_selected)
        list_hdr.addWidget(rm_btn)
        clr_btn = QPushButton("Clear")
        clr_btn.setObjectName("ghostBtn")
        clr_btn.clicked.connect(self._clear_files)
        list_hdr.addWidget(clr_btn)
        ic.addLayout(list_hdr)

        self.file_list = QListWidget()
        self.file_list.setMinimumHeight(74)
        self.file_list.setMaximumHeight(110)
        ic.addWidget(self.file_list)
        root.addWidget(in_card)

        # Model & Mode card
        model_card = QFrame()
        model_card.setObjectName("card")
        mc = QVBoxLayout(model_card)
        mc.setContentsMargins(12, 12, 12, 12)
        mc.setSpacing(8)

        m_hdr = QHBoxLayout()
        ml = QLabel("MODEL & STEMS")
        ml.setObjectName("sectionTitle")
        m_hdr.addWidget(ml)
        m_hdr.addStretch()
        rescan_btn = QPushButton("Rescan Models")
        rescan_btn.setObjectName("ghostBtn")
        rescan_btn.clicked.connect(self._scan_models)
        m_hdr.addWidget(rescan_btn)
        mc.addLayout(m_hdr)

        self.model_combo = QComboBox()
        self.model_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.model_combo.setMinimumContentsLength(22)
        self.model_combo.currentIndexChanged.connect(self._on_model_changed)
        mc.addWidget(self.model_combo)

        self.model_desc_lbl = QLabel("")
        self.model_desc_lbl.setWordWrap(True)
        self.model_desc_lbl.setObjectName("mutedText")
        mc.addWidget(self.model_desc_lbl)

        self.model_warn_lbl = QLabel("")
        self.model_warn_lbl.setWordWrap(True)
        self.model_warn_lbl.setObjectName("warningText")
        self.model_warn_lbl.hide()
        mc.addWidget(self.model_warn_lbl)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        for key, text, tip in MODE_OPTIONS:
            btn = QPushButton(text)
            btn.setObjectName("segmentBtn")
            btn.setCheckable(True)
            btn.setToolTip(tip)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.mode_group.addButton(btn)
            self.mode_buttons[key] = btn
            btn.clicked.connect(self._update_mode_detail)
            mode_row.addWidget(btn, 1)
        mc.addLayout(mode_row)

        self.mode_detail_lbl = QLabel("")
        self.mode_detail_lbl.setObjectName("mutedText")
        mc.addWidget(self.mode_detail_lbl)
        root.addWidget(model_card)

        # Performance & Output card
        out_card = QFrame()
        out_card.setObjectName("card")
        oc = QVBoxLayout(out_card)
        oc.setContentsMargins(12, 12, 12, 12)
        oc.setSpacing(8)

        pl = QLabel("PERFORMANCE & OUTPUT")
        pl.setObjectName("sectionTitle")
        oc.addWidget(pl)

        row1 = QHBoxLayout()
        p_lbl = QLabel("Preset")
        p_lbl.setFixedWidth(54)
        p_lbl.setObjectName("mutedText")
        row1.addWidget(p_lbl)
        self.preset_combo = QComboBox()
        self.preset_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.preset_combo.setMinimumContentsLength(20)
        for key, data in PRESET_OPTIONS.items():
            self.preset_combo.addItem(f"{data['label']} — {data['detail']}", key)
        row1.addWidget(self.preset_combo, 1)
        oc.addLayout(row1)

        row2 = QHBoxLayout()
        t_lbl = QLabel("Threads")
        t_lbl.setFixedWidth(54)
        t_lbl.setObjectName("mutedText")
        row2.addWidget(t_lbl)
        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(1, max(1, self.hw.cpu_count))
        row2.addWidget(self.threads_spin)
        row2.addStretch()
        f_lbl = QLabel("Format")
        f_lbl.setObjectName("mutedText")
        row2.addWidget(f_lbl)
        self.format_combo = QComboBox()
        for key, label in FORMAT_OPTIONS:
            self.format_combo.addItem(label, key)
        self.format_combo.setMinimumWidth(155)
        row2.addWidget(self.format_combo)
        oc.addLayout(row2)

        row3 = QHBoxLayout()
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setPlaceholderText("Select output folder...")
        row3.addWidget(self.output_dir_edit, 1)
        browse_out = QPushButton("Browse")
        browse_out.clicked.connect(self._browse_output_folder)
        row3.addWidget(browse_out)
        oc.addLayout(row3)

        self.subfolder_cb = QCheckBox("Create a subfolder for each track")
        oc.addWidget(self.subfolder_cb)
        root.addWidget(out_card)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setMinimumHeight(38)
        cancel_btn.clicked.connect(self.cancelled.emit)
        btn_row.addWidget(cancel_btn)

        self.start_btn = QPushButton("Start Splitting")
        self.start_btn.setObjectName("primaryBtn")
        self.start_btn.setMinimumHeight(38)
        self.start_btn.setMinimumWidth(150)
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self._submit)
        btn_row.addWidget(self.start_btn)
        root.addLayout(btn_row)

    def _apply_defaults(self) -> None:
        self.output_dir_edit.setText(str(self.cfg.get("output_dir", "")))
        self.subfolder_cb.setChecked(bool(self.cfg.get("create_track_subfolder", True)))

        saved_threads = int(self.cfg.get("cpu_threads", self.hw.recommended_threads))
        self.threads_spin.setValue(max(1, min(self.hw.cpu_count, saved_threads)))

        saved_preset = self.cfg.get("preset", "balanced" if self.hw.has_cuda else "fast")
        p_idx = self.preset_combo.findData(saved_preset)
        if p_idx >= 0:
            self.preset_combo.setCurrentIndex(p_idx)

        saved_fmt = self.cfg.get("output_format", "wav")
        f_idx = self.format_combo.findData(saved_fmt)
        if f_idx >= 0:
            self.format_combo.setCurrentIndex(f_idx)

        saved_mode = self.cfg.get("mode", "4stem")
        if saved_mode in self.mode_buttons:
            self.mode_buttons[saved_mode].setChecked(True)
        else:
            self.mode_buttons["4stem"].setChecked(True)

        self._scan_models()

    def _scan_models(self) -> None:
        models = discover_local_models()
        self.model_combo.blockSignals(True)
        self.model_combo.clear()

        preferred = self.cfg.get("model", "htdemucs")
        available: list[str] = []
        missing: list[str] = []
        for name, info in models.items():
            if info.available:
                available.append(name)
                label = f"{info.spec.name}  —  {info.spec.tag} ({info.total_size_mb:.0f} MB)"
                self.model_combo.addItem(label, name)
            else:
                missing.append(name)

        if available:
            target = preferred if preferred in available else available[0]
            idx = self.model_combo.findData(target)
            if idx >= 0:
                self.model_combo.setCurrentIndex(idx)
            self.model_combo.setEnabled(True)
        else:
            self.model_combo.addItem("No local models found in ./models/", None)
            self.model_combo.setEnabled(False)

        self.model_combo.blockSignals(False)
        self._on_model_changed()

        if not available:
            self.model_warn_lbl.setText(
                f"No Demucs models found in {MODELS_DIR}. Run download_models_once.bat first."
            )
            self.model_warn_lbl.show()
        elif missing:
            self.model_warn_lbl.setText(
                f"Not installed locally: {', '.join(missing)}."
            )
            self.model_warn_lbl.show()
        else:
            self.model_warn_lbl.hide()

    def _selected_mode(self) -> str:
        for k, btn in self.mode_buttons.items():
            if btn.isChecked():
                return k
        return "4stem"

    def _on_model_changed(self) -> None:
        name = self.model_combo.currentData()
        if not name:
            self.model_desc_lbl.setText("Place Demucs model weights inside ./models/ to split offline.")
            for btn in self.mode_buttons.values():
                btn.setEnabled(False)
            self._last_model_name = None
            return

        spec = MODEL_SPECS[name]
        self.model_desc_lbl.setText(spec.description)

        supports_6 = "guitar" in spec.stems
        switched = name != self._last_model_name
        self._last_model_name = name

        self.mode_buttons["2stem"].setEnabled(True)
        self.mode_buttons["4stem"].setEnabled(True)
        self.mode_buttons["6stem"].setEnabled(supports_6)

        if not supports_6 and self._selected_mode() == "6stem":
            self.mode_buttons["4stem"].setChecked(True)
        elif supports_6:
            if not self._initializing and switched:
                self.mode_buttons["6stem"].setChecked(True)
            elif self._initializing and self.cfg.get("mode") == "6stem":
                self.mode_buttons["6stem"].setChecked(True)

        self._update_mode_detail()

    def _update_mode_detail(self) -> None:
        mode = self._selected_mode()
        for k, _label, tip in MODE_OPTIONS:
            if k == mode:
                self.mode_detail_lbl.setText(tip)
                break

    def browse_files(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_AUDIO_EXTS))
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Audio Files",
            str(Path.home() / "Music"),
            f"Audio Files ({exts});;All Files (*.*)",
        )
        if files:
            self.add_files([Path(f) for f in files])

    def add_files(self, paths: list[Path]) -> None:
        existing = {str(p.resolve()) for p in self.selected_files}
        for p in paths:
            if not p.is_file() or p.suffix.lower() not in SUPPORTED_AUDIO_EXTS:
                continue
            rp = str(p.resolve())
            if rp not in existing:
                self.selected_files.append(p)
                existing.add(rp)
        self._refresh_list()

    def _remove_selected(self) -> None:
        row = self.file_list.currentRow()
        if 0 <= row < len(self.selected_files):
            self.selected_files.pop(row)
            self._refresh_list()

    def _clear_files(self) -> None:
        self.selected_files.clear()
        self._refresh_list()

    def _refresh_list(self) -> None:
        self.file_list.clear()
        for p in self.selected_files:
            item = QListWidgetItem(p.name)
            item.setToolTip(str(p))
            self.file_list.addItem(item)
        n = len(self.selected_files)
        self.file_count_lbl.setText(f"{n} file selected" if n == 1 else f"{n} files selected")

    def _browse_output_folder(self) -> None:
        cur = self.output_dir_edit.text().strip() or str(Path.home() / "Music")
        chosen = QFileDialog.getExistingDirectory(self, "Select Output Folder", cur)
        if chosen:
            self.output_dir_edit.setText(chosen)

    def _submit(self) -> None:
        if not self.selected_files:
            QMessageBox.information(
                self, "No Files Selected", "Drop audio files or click Browse Files first."
            )
            return

        model_name = self.model_combo.currentData()
        if not model_name:
            QMessageBox.critical(
                self,
                "No Local Model Found",
                f"No Demucs model weights were found in:\n{MODELS_DIR}\n\n"
                "Run 'download_models_once.bat' while online and copy the 'models' folder here.",
            )
            return

        info = discover_local_models().get(model_name)
        if info is None or not info.available:
            msg = format_missing_model_message(info) if info else f"Model '{model_name}' missing."
            QMessageBox.critical(self, "Model Missing (Offline Mode)", msg)
            return

        out_dir_str = self.output_dir_edit.text().strip()
        if not out_dir_str:
            QMessageBox.warning(self, "Output Folder Required", "Please select an output folder.")
            return

        mode = self._selected_mode()
        preset_key = self.preset_combo.currentData() or "balanced"
        preset = PRESET_OPTIONS[preset_key]
        out_fmt = self.format_combo.currentData() or "wav"
        threads = int(self.threads_spin.value())
        subfolder = self.subfolder_cb.isChecked()

        # Persist user choices
        self.cfg["model"] = model_name
        self.cfg["mode"] = mode
        self.cfg["preset"] = preset_key
        self.cfg["output_format"] = out_fmt
        self.cfg["cpu_threads"] = threads
        self.cfg["output_dir"] = out_dir_str
        self.cfg["create_track_subfolder"] = subfolder
        save_config(self.cfg)

        job = SeparationJob(
            tracks=list(self.selected_files),
            model_name=model_name,
            mode=mode,
            output_dir=Path(out_dir_str),
            output_format=out_fmt,
            wav_bits=int(self.cfg.get("wav_bits", 16)),
            mp3_bitrate=int(self.cfg.get("mp3_bitrate", 320)),
            device=self.hw.device,
            shifts=int(preset["shifts"]),
            overlap=float(preset["overlap"]),
            segment=preset["segment"],
            cpu_threads=threads,
            create_track_subfolder=subfolder,
        )
        self.result_job = job
        self.accepted.emit(job)