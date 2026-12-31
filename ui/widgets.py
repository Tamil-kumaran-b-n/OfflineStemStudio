from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core.constants import STEM_CATALOG, get_stem_color, get_stem_label
from core.env import ICONS_DIR, SUPPORTED_AUDIO_EXTS
from ui.waveform_widget import StemWaveBar


def load_local_icon(name: str) -> QIcon:
    path = ICONS_DIR / f"{name}.svg"
    if path.is_file():
        return QIcon(str(path))
    return QIcon()


class DropZoneWidget(QFrame):
    """Drag-and-drop card with Browse button for adding local audio files."""

    files_dropped = Signal(list)
    browse_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setProperty("dragActive", False)
        self.setMinimumHeight(112)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_lbl = QLabel()
        icon = load_local_icon("upload")
        if not icon.isNull():
            icon_lbl.setPixmap(icon.pixmap(QSize(26, 26)))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_lbl)

        title = QLabel("Drop audio files here")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 13px; font-weight: 700; color: #f1f5f9;")
        layout.addWidget(title)

        sub = QLabel(".mp3  •  .wav  •  .flac  •  .m4a  •  .ogg")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet("font-size: 11px; color: #6f809b;")
        layout.addWidget(sub)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        browse_btn = QPushButton("Browse Files")
        browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_btn.setMinimumHeight(30)
        browse_btn.clicked.connect(self.browse_clicked.emit)
        btn_row.addWidget(browse_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

    def _set_drag_active(self, active: bool) -> None:
        self.setProperty("dragActive", active)
        self.style().unpolish(self)
        self.style().polish(self)

    @staticmethod
    def _extract_audio_paths(mime_data) -> list[Path]:
        paths: list[Path] = []
        if not mime_data.hasUrls():
            return paths
        for url in mime_data.urls():
            local = url.toLocalFile()
            if not local:
                continue
            p = Path(local)
            if p.is_file() and p.suffix.lower() in SUPPORTED_AUDIO_EXTS:
                paths.append(p)
            elif p.is_dir():
                for child in sorted(p.iterdir()):
                    if child.is_file() and child.suffix.lower() in SUPPORTED_AUDIO_EXTS:
                        paths.append(child)
        return paths

    def dragEnterEvent(self, event) -> None:
        if self._extract_audio_paths(event.mimeData()):
            self._set_drag_active(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._set_drag_active(False)
        files = self._extract_audio_paths(event.mimeData())
        if files:
            self.files_dropped.emit(files)
            event.acceptProposedAction()
        else:
            event.ignore()


class StageIndicator(QWidget):
    """Crisp Loading → Separating → Exporting → Done stage pill bar."""

    STAGES = [
        ("loading", "Loading"),
        ("separating", "Separating"),
        ("exporting", "Exporting"),
        ("done", "Done"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self._pills: dict[str, QLabel] = {}
        for idx, (key, label) in enumerate(self.STAGES):
            pill = QLabel(label)
            pill.setObjectName("stagePill")
            pill.setProperty("state", "idle")
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(pill)
            self._pills[key] = pill
            if idx < len(self.STAGES) - 1:
                arrow = QLabel("›")
                arrow.setStyleSheet("color: #41506b; font-size: 14px; font-weight: 700;")
                layout.addWidget(arrow)
        layout.addStretch()

    def set_stage(self, stage: str) -> None:
        order = [k for k, _ in self.STAGES]
        for idx, key in enumerate(order):
            pill = self._pills[key]
            if stage == "idle" or stage == "cancelled":
                state = "idle"
            elif stage == "error":
                state = "error" if key == "loading" else "idle"
            elif stage == "done":
                state = "done"
            else:
                try:
                    cur_idx = order.index(stage)
                except ValueError:
                    cur_idx = -1
                if idx < cur_idx:
                    state = "done"
                elif idx == cur_idx:
                    state = "active"
                else:
                    state = "idle"
            pill.setProperty("state", state)
            pill.style().unpolish(pill)
            pill.style().polish(pill)


class StemTrackRow(QFrame):
    """Studio mixer row for a single stem with Mute/Solo, volume, waveform, and reveal."""

    mix_changed = Signal()
    seek_requested = Signal(float)
    reveal_requested = Signal(str)
    clarify_requested = Signal(str)

    def __init__(self, stem_key: str, file_path: str = "", parent=None):
        super().__init__(parent)
        self.stem_key = stem_key
        self.file_path = file_path
        self.setObjectName("stemRowCard")
        self.setProperty("muted", False)

        meta = STEM_CATALOG.get(stem_key)
        color = get_stem_color(stem_key)
        label_text = get_stem_label(stem_key)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(10)

        # Left channel strip
        left = QWidget()
        left.setFixedWidth(196)
        left_v = QVBoxLayout(left)
        left_v.setContentsMargins(0, 0, 0, 0)
        left_v.setSpacing(5)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)

        icon_lbl = QLabel()
        icon_name = meta.icon_name if meta else "other"
        icon = load_local_icon(icon_name)
        if not icon.isNull():
            icon_lbl.setPixmap(icon.pixmap(QSize(16, 16)))
        icon_lbl.setFixedWidth(18)
        top_row.addWidget(icon_lbl)

        name_lbl = QLabel(label_text)
        name_lbl.setStyleSheet(
            f"font-size: 12px; font-weight: 700; color: {color.name()};"
        )
        top_row.addWidget(name_lbl, 1)

        self.mute_btn = QPushButton("M")
        self.mute_btn.setObjectName("muteBtn")
        self.mute_btn.setCheckable(True)
        self.mute_btn.setFixedSize(26, 22)
        self.mute_btn.setToolTip(f"Mute {label_text}")
        self.mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mute_btn.clicked.connect(self.mix_changed.emit)
        top_row.addWidget(self.mute_btn)

        self.solo_btn = QPushButton("S")
        self.solo_btn.setObjectName("soloBtn")
        self.solo_btn.setCheckable(True)
        self.solo_btn.setFixedSize(26, 22)
        self.solo_btn.setToolTip(f"Solo {label_text}")
        self.solo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.solo_btn.clicked.connect(self.mix_changed.emit)
        top_row.addWidget(self.solo_btn)

        left_v.addLayout(top_row)

        vol_row = QHBoxLayout()
        vol_row.setSpacing(6)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 150)
        self.slider.setValue(100)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.valueChanged.connect(self._on_slider)
        vol_row.addWidget(self.slider, 1)

        self.vol_lbl = QLabel("100%")
        self.vol_lbl.setFixedWidth(36)
        self.vol_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.vol_lbl.setStyleSheet("font-size: 11px; color: #8b9bb4;")
        vol_row.addWidget(self.vol_lbl)
        left_v.addLayout(vol_row)

        outer.addWidget(left)

        # Interactive waveform
        self.wave = StemWaveBar(color)
        self.wave.setMinimumWidth(140)
        self.wave.seek_requested.connect(self.seek_requested.emit)
        outer.addWidget(self.wave, 1)

        # Clarify / De-Bleed FX button
        self.fx_btn = QPushButton("FX")
        self.fx_btn.setObjectName("soloBtn")
        self.fx_btn.setCheckable(False)
        self.fx_btn.setFixedSize(32, 32)
        self.fx_btn.setToolTip(f"Clarify / reduce synth bleed on {label_text}")
        self.fx_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fx_btn.clicked.connect(lambda: self.clarify_requested.emit(self.stem_key))
        outer.addWidget(self.fx_btn)

        # Reveal button
        self.reveal_btn = QPushButton()
        self.reveal_btn.setIcon(load_local_icon("folder"))
        self.reveal_btn.setIconSize(QSize(15, 15))
        self.reveal_btn.setFixedSize(32, 32)
        self.reveal_btn.setToolTip(f"Show {label_text} file in Explorer")
        self.reveal_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reveal_btn.clicked.connect(lambda: self.reveal_requested.emit(self.file_path))
        outer.addWidget(self.reveal_btn)

    def _on_slider(self, value: int) -> None:
        self.vol_lbl.setText(f"{value}%")
        self.mix_changed.emit()

    def set_fx_active(self, active: bool) -> None:
        if active:
            self.fx_btn.setStyleSheet(
                "background: rgba(34, 211, 238, 0.18); border: 1px solid #22d3ee; "
                "color: #67e8f9; font-weight: 700; border-radius: 6px; padding: 0px;"
            )
            self.fx_btn.setToolTip(f"Clarify FX active on {get_stem_label(self.stem_key)} (click to edit/revert)")
        else:
            self.fx_btn.setStyleSheet("")
            self.fx_btn.setToolTip(f"Clarify / reduce synth bleed on {get_stem_label(self.stem_key)}")

    def set_audible_style(self, audible: bool) -> None:
        self.wave.set_active(audible)
        self.setProperty("muted", not audible)
        self.style().unpolish(self)
        self.style().polish(self)

    def gain(self, any_solo: bool) -> float:
        if self.mute_btn.isChecked():
            return 0.0
        if any_solo and not self.solo_btn.isChecked():
            return 0.0
        return self.slider.value() / 100.0
