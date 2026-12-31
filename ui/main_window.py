from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from audio.engine import AudioEngine
from core.constants import get_stem_color, get_stem_label
from core.env import (
    APP_NAME,
    ASSETS_DIR,
    MODELS_DIR,
    get_ffmpeg_status,
    load_config,
    save_config,
)
from core.hardware import detect_hardware
from core.library import LibraryStore
from core.models import ModelCache, discover_local_models
from ui.clarify_dialog import ClarifyDialog
from ui.modal_overlay import BlurModalOverlay
from ui.theme import APP_STYLESHEET
from ui.upload_dialog import UploadDialog
from ui.widgets import DropZoneWidget, StageIndicator, StemTrackRow, load_local_icon
from workers.preview_loader import PreviewLoaderWorker
from workers.separation_worker import SeparationJob, SeparationWorker


def _fmt_time(seconds: float) -> str:
    sec = max(0, int(seconds))
    return f"{sec // 60}:{sec % 60:02d}"


def _fmt_date(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%d %b %Y, %H:%M")
    except Exception:
        return ""


def _open_in_explorer(path: Path) -> None:
    """Open a folder or select a file in Windows Explorer safely."""
    try:
        if os.name == "nt":
            if path.is_file():
                subprocess.Popen(["explorer", "/select,", str(path)])
            else:
                path.mkdir(parents=True, exist_ok=True)
                os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            target = path.parent if path.is_file() else path
            subprocess.Popen(["xdg-open", str(target)])
    except Exception:
        pass


class _UploadHeroFrame(QFrame):
    """Home page drop-enabled Upload banner card."""

    def __init__(self, on_files_dropped, parent=None):
        super().__init__(parent)
        self.setObjectName("uploadHeroCard")
        self.setProperty("dragActive", False)
        self.setAcceptDrops(True)
        self._on_files_dropped = on_files_dropped

    def _set_active(self, active: bool) -> None:
        self.setProperty("dragActive", active)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event) -> None:
        if DropZoneWidget._extract_audio_paths(event.mimeData()):
            self._set_active(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._set_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._set_active(False)
        files = DropZoneWidget._extract_audio_paths(event.mimeData())
        if files:
            self._on_files_dropped(files)
            event.acceptProposedAction()
        else:
            event.ignore()


class StemStudioWindow(QMainWindow):
    """Offline Stem Studio — Home/Library page + Background Rendering + Studio Mixer."""

    playback_finished = Signal()

    def __init__(self, initial_files: list[Path] | None = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — 100% Offline")
        self.setAcceptDrops(True)

        ico_path = ASSETS_DIR / "app_icon.ico"
        if ico_path.is_file():
            self.setWindowIcon(QIcon(str(ico_path)))
        else:
            app_icon = load_local_icon("app")
            if not app_icon.isNull():
                self.setWindowIcon(app_icon)

        self.cfg: dict[str, Any] = load_config()
        self.resize(int(self.cfg.get("window_width", 1240)), int(self.cfg.get("window_height", 780)))
        self.setMinimumSize(940, 620)

        self.hw = detect_hardware()
        self.ffmpeg_info = get_ffmpeg_status()
        self.store = LibraryStore()
        self.model_cache = ModelCache()

        self.songs: list[dict[str, Any]] = []
        self.current_song: dict[str, Any] | None = None
        self.worker: SeparationWorker | None = None
        self.preview_loader: PreviewLoaderWorker | None = None
        self.stem_rows: dict[str, StemTrackRow] = {}
        self.original_stems_audio: dict[str, Any] = {}
        self.modified_stems: set[str] = set()
        self.sample_rate = 44100
        self.total_frames = 0
        self.seeking = False

        self.engine = AudioEngine(self.playback_finished.emit)
        self.playback_finished.connect(self._on_playback_finished)

        self._build_ui()
        # ALWAYS start on Home / Library page (index 0)
        self.stack.setCurrentIndex(0)
        self.refresh_library()

        if self.cfg.get("log_expanded", False):
            self._set_log_expanded(True)

        self.ui_timer = QTimer(self)
        self.ui_timer.setInterval(35)
        self.ui_timer.timeout.connect(self._sync_ui_clock)

        local_ready = [n for n, info in discover_local_models().items() if info.available]
        self._append_log(
            f"{APP_NAME} started (100% offline). Hardware: {self.hw.badge_text} | "
            f"Models ({len(local_ready)}): {', '.join(local_ready) or 'none'} | "
            f"Library tracks: {len(self.songs)}"
        )
        if not self.ffmpeg_info["ready"]:
            self._append_log(
                "Note: ffmpeg.exe/ffprobe.exe not found in ./bin/ (WAV/MP3/FLAC/OGG still work natively)."
            )

        if initial_files:
            # Open Upload modal pre-filled with CLI / Open With audio files
            QTimer.singleShot(150, lambda: self.open_upload_dialog(initial_files))

    # ------------------------------------------------------------------ UI Build
    def _build_ui(self) -> None:
        self.setStyleSheet(APP_STYLESHEET)

        root = QWidget()
        root.setObjectName("rootCanvas")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- Persistent Top Header Bar ----
        header = QFrame()
        header.setObjectName("headerBar")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 12, 20, 12)
        hl.setSpacing(12)

        logo = QLabel()
        app_ico = load_local_icon("app")
        if not app_ico.isNull():
            logo.setPixmap(app_ico.pixmap(QSize(34, 34)))
        hl.addWidget(logo)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title_lbl = QLabel("Offline Stem Studio")
        title_lbl.setObjectName("appTitle")
        sub_lbl = QLabel("Powered by Meta Demucs • Zero Cloud • Studio Local Engine")
        sub_lbl.setObjectName("appSubtitle")
        title_col.addWidget(title_lbl)
        title_col.addWidget(sub_lbl)
        hl.addLayout(title_col)

        hl.addStretch()

        self.device_badge = QLabel(self.hw.badge_text)
        self.device_badge.setObjectName("deviceBadge")
        self.device_badge.setProperty("cuda", self.hw.has_cuda)
        hl.addWidget(self.device_badge)

        offline_badge = QLabel("● 100% OFFLINE")
        offline_badge.setObjectName("offlineBadge")
        offline_badge.setToolTip(f"Zero runtime network calls. Local models: {MODELS_DIR}")
        hl.addWidget(offline_badge)

        self.open_out_btn = QPushButton("Open Output Folder")
        self.open_out_btn.setIcon(load_local_icon("folder"))
        self.open_out_btn.setIconSize(QSize(15, 15))
        self.open_out_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_out_btn.clicked.connect(self.open_output_folder)
        hl.addWidget(self.open_out_btn)

        outer.addWidget(header)

        # ---- Two-Page Stack: [0] Home / Library, [1] Studio / Player ----
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_home_page())
        self.stack.addWidget(self._build_studio_page())
        outer.addWidget(self.stack, 1)

        # ---- Reusable In-App Blurred Modal Overlay ----
        self.modal_overlay = BlurModalOverlay(self)

    def _build_home_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("rootCanvas")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(14)

        # ---- Upload Hero Banner ----
        hero = _UploadHeroFrame(self.open_upload_dialog)
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(22, 18, 22, 18)
        hl.setSpacing(16)

        up_icon = QLabel()
        ico = load_local_icon("upload")
        if not ico.isNull():
            up_icon.setPixmap(ico.pixmap(QSize(34, 34)))
        hl.addWidget(up_icon)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(3)
        ht_title = QLabel("Split a new track offline")
        ht_title.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")
        ht_sub = QLabel(
            "Drag & drop audio files anywhere here, or click Upload to choose files, "
            "model (2 / 4 / 6 stems), quality preset, and output format."
        )
        ht_sub.setWordWrap(True)
        ht_sub.setObjectName("mutedText")
        hero_text.addWidget(ht_title)
        hero_text.addWidget(ht_sub)
        hl.addLayout(hero_text, 1)

        self.upload_btn = QPushButton("+ Upload")
        self.upload_btn.setObjectName("primaryBtn")
        self.upload_btn.setMinimumHeight(42)
        self.upload_btn.setMinimumWidth(140)
        self.upload_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.upload_btn.clicked.connect(lambda: self.open_upload_dialog())
        hl.addWidget(self.upload_btn)

        layout.addWidget(hero)

        # ---- Background Rendering / Progress Card (shown directly on Home page) ----
        self.bg_card = QFrame()
        self.bg_card.setObjectName("card")
        pc = QVBoxLayout(self.bg_card)
        pc.setContentsMargins(16, 12, 16, 12)
        pc.setSpacing(8)

        top_row = QHBoxLayout()
        self.bg_title_lbl = QLabel("Splitting / rendering in background...")
        self.bg_title_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #22d3ee;")
        top_row.addWidget(self.bg_title_lbl)
        top_row.addSpacing(8)
        self.stage_indicator = StageIndicator()
        top_row.addWidget(self.stage_indicator, 1)
        self.eta_lbl = QLabel("ETA --:--")
        self.eta_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #94a3b8;")
        top_row.addWidget(self.eta_lbl)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("dangerBtn")
        self.cancel_btn.setFixedHeight(30)
        self.cancel_btn.setStyleSheet("padding: 4px 12px; font-size: 12px;")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_separation)
        top_row.addWidget(self.cancel_btn)
        pc.addLayout(top_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        pc.addWidget(self.progress_bar)

        status_row = QHBoxLayout()
        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("font-size: 12px; color: #b8c6db;")
        status_row.addWidget(self.status_lbl, 1)
        self.pct_lbl = QLabel("0%")
        self.pct_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #22d3ee;")
        status_row.addWidget(self.pct_lbl)
        pc.addLayout(status_row)

        self.bg_card.hide()
        layout.addWidget(self.bg_card)

        # ---- Persistent Library Header ----
        lib_hdr = QHBoxLayout()
        lib_title = QLabel("Your Library")
        lib_title.setStyleSheet("font-size: 18px; font-weight: 700; color: #f8fafc;")
        lib_hdr.addWidget(lib_title)
        self.lib_count_lbl = QLabel("0 tracks")
        self.lib_count_lbl.setObjectName("metaChip")
        lib_hdr.addWidget(self.lib_count_lbl)
        lib_hdr.addStretch()

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search tracks...")
        self.search_edit.setFixedWidth(240)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._render_library_cards)
        lib_hdr.addWidget(self.search_edit)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.clicked.connect(self.refresh_library)
        lib_hdr.addWidget(refresh_btn)
        layout.addLayout(lib_hdr)

        # ---- Library Scroll List ----
        self.lib_scroll = QScrollArea()
        self.lib_scroll.setWidgetResizable(True)
        self.lib_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.lib_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lib_scroll.viewport().setAutoFillBackground(False)

        self.lib_container = QWidget()
        self.lib_container.setObjectName("scrollContent")
        self.lib_container.setAutoFillBackground(False)
        self.lib_layout = QVBoxLayout(self.lib_container)
        self.lib_layout.setContentsMargins(0, 0, 6, 0)
        self.lib_layout.setSpacing(10)
        self.lib_scroll.setWidget(self.lib_container)
        layout.addWidget(self.lib_scroll, 1)

        # ---- Collapsible Activity Log ----
        log_card = QFrame()
        log_card.setObjectName("card")
        lc = QVBoxLayout(log_card)
        lc.setContentsMargins(14, 6, 14, 8)
        lc.setSpacing(6)

        log_hdr = QHBoxLayout()
        self.log_toggle_btn = QPushButton("▸ Activity Log")
        self.log_toggle_btn.setObjectName("ghostBtn")
        self.log_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.log_toggle_btn.clicked.connect(self.toggle_log_panel)
        log_hdr.addWidget(self.log_toggle_btn)
        log_hdr.addStretch()
        self.clear_log_btn = QPushButton("Clear Log")
        self.clear_log_btn.setObjectName("ghostBtn")
        self.clear_log_btn.clicked.connect(lambda: self.log_view.clear())
        self.clear_log_btn.hide()
        log_hdr.addWidget(self.clear_log_btn)
        lc.addLayout(log_hdr)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setFixedHeight(120)
        self.log_view.hide()
        lc.addWidget(self.log_view)
        layout.addWidget(log_card)

        return page

    def _build_studio_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("rootCanvas")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 14, 20, 16)
        layout.setSpacing(12)

        # Studio Top Navigation Row
        top = QHBoxLayout()
        top.setSpacing(10)
        back_btn = QPushButton("← Library")
        back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        back_btn.clicked.connect(self.go_home)
        top.addWidget(back_btn)

        self.studio_title_lbl = QLabel("Track")
        self.studio_title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")
        self.studio_title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(self.studio_title_lbl, 1)

        # Compact background progress indicator if splitting while previewing another song
        self.studio_bg_pill = QFrame()
        self.studio_bg_pill.setObjectName("bgJobPill")
        sbp = QHBoxLayout(self.studio_bg_pill)
        sbp.setContentsMargins(10, 4, 10, 4)
        self.studio_bg_lbl = QLabel("Rendering... 0%")
        self.studio_bg_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #22d3ee;")
        sbp.addWidget(self.studio_bg_lbl)
        self.studio_bg_pill.hide()
        top.addWidget(self.studio_bg_pill)

        reset_btn = QPushButton("Reset Mix")
        reset_btn.clicked.connect(self.reset_mixer)
        top.addWidget(reset_btn)

        folder_btn = QPushButton("Show Folder")
        folder_btn.setIcon(load_local_icon("folder"))
        folder_btn.setIconSize(QSize(15, 15))
        folder_btn.clicked.connect(self.open_current_track_folder)
        top.addWidget(folder_btn)
        layout.addLayout(top)

        # Mixer Card
        mixer_card = QFrame()
        mixer_card.setObjectName("card")
        mixer_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        mc = QVBoxLayout(mixer_card)
        mc.setContentsMargins(16, 14, 16, 14)
        mc.setSpacing(10)

        meta_hdr = QHBoxLayout()
        mix_sec = QLabel("STEM MIXER")
        mix_sec.setObjectName("sectionTitle")
        meta_hdr.addWidget(mix_sec)
        self.studio_meta_lbl = QLabel("")
        self.studio_meta_lbl.setObjectName("mutedText")
        meta_hdr.addWidget(self.studio_meta_lbl)
        meta_hdr.addStretch()
        mc.addLayout(meta_hdr)

        self.stems_scroll = QScrollArea()
        self.stems_scroll.setWidgetResizable(True)
        self.stems_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.stems_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stems_scroll.viewport().setAutoFillBackground(False)

        self.stems_container = QWidget()
        self.stems_container.setObjectName("scrollContent")
        self.stems_container.setAutoFillBackground(False)
        self.stems_layout = QVBoxLayout(self.stems_container)
        self.stems_layout.setContentsMargins(0, 0, 6, 0)
        self.stems_layout.setSpacing(8)
        self.stems_scroll.setWidget(self.stems_container)
        mc.addWidget(self.stems_scroll, 1)

        # Master Transport Footer
        transport_bar = QFrame()
        transport_bar.setObjectName("transportBar")
        tl = QVBoxLayout(transport_bar)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(6)

        self.master_seek = QSlider(Qt.Orientation.Horizontal)
        self.master_seek.setRange(0, 1000)
        self.master_seek.setEnabled(False)
        self.master_seek.sliderPressed.connect(lambda: setattr(self, "seeking", True))
        self.master_seek.sliderReleased.connect(
            lambda: self._seek_to_ratio(self.master_seek.value() / 1000.0)
        )
        tl.addWidget(self.master_seek)

        t_btns = QHBoxLayout()
        self.elapsed_lbl = QLabel("0:00")
        self.elapsed_lbl.setStyleSheet("font-size: 11px; color: #94a3b8; font-weight: 600;")
        t_btns.addWidget(self.elapsed_lbl)
        t_btns.addStretch()

        self.play_btn = QPushButton()
        self.play_btn.setObjectName("playBtn")
        self.play_btn.setFixedSize(44, 44)
        self.play_btn.setIcon(load_local_icon("play"))
        self.play_btn.setIconSize(QSize(18, 18))
        self.play_btn.setEnabled(False)
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.clicked.connect(self.toggle_playback)
        t_btns.addWidget(self.play_btn)

        self.stop_btn = QPushButton()
        self.stop_btn.setFixedSize(38, 38)
        self.stop_btn.setIcon(load_local_icon("stop"))
        self.stop_btn.setIconSize(QSize(14, 14))
        self.stop_btn.setEnabled(False)
        self.stop_btn.setToolTip("Stop")
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.clicked.connect(self.stop_playback)
        t_btns.addWidget(self.stop_btn)

        t_btns.addStretch()
        self.duration_lbl = QLabel("0:00")
        self.duration_lbl.setStyleSheet("font-size: 11px; color: #94a3b8; font-weight: 600;")
        t_btns.addWidget(self.duration_lbl)
        tl.addLayout(t_btns)
        mc.addWidget(transport_bar)

        layout.addWidget(mixer_card, 1)
        return page

    # ------------------------------------------------------- Library & Recovery
    def _extra_scan_roots(self) -> list[Path]:
        roots: list[Path] = []
        out_str = str(self.cfg.get("output_dir") or "").strip()
        if out_str:
            roots.append(Path(out_str))
        default_sep = Path.home() / "Music" / "Separated Stems"
        if default_sep not in roots:
            roots.append(default_sep)
        return roots

    def refresh_library(self) -> None:
        self.songs = self.store.load_and_reconcile(self._extra_scan_roots())
        n = len(self.songs)
        self.lib_count_lbl.setText("1 track" if n == 1 else f"{n} tracks")
        self._render_library_cards()

    def _clear_layout_widgets(self, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _render_library_cards(self) -> None:
        self._clear_layout_widgets(self.lib_layout)
        query = self.search_edit.text().strip().lower()
        filtered = [
            s for s in self.songs
            if not query or query in str(s.get("title", "")).lower()
        ]

        if not filtered:
            msg = (
                "No matching tracks found."
                if query
                else "No tracks yet. Click '+ Upload' above to split your first song offline."
            )
            empty = QLabel(msg)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet("color: #64748b; font-size: 13px; padding: 56px;")
            self.lib_layout.addWidget(empty)
            self.lib_layout.addStretch()
            return

        for song in filtered:
            card = self._create_library_card(song)
            self.lib_layout.addWidget(card)
        self.lib_layout.addStretch()

    def _create_library_card(self, song: dict[str, Any]) -> QFrame:
        card = QFrame()
        card.setObjectName("libraryCard")
        row = QHBoxLayout(card)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(12)

        info_col = QVBoxLayout()
        info_col.setSpacing(5)
        info_col.setContentsMargins(0, 0, 0, 0)

        info_widget = QWidget()
        info_widget.setStyleSheet("background: transparent;")
        info_widget.setMinimumWidth(0)
        info_widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        info_widget.setLayout(info_col)

        title = QLabel(song["title"])
        title.setStyleSheet("font-size: 14px; font-weight: 700; color: #f1f5f9;")
        title.setWordWrap(True)
        title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        title.setMinimumWidth(0)
        title.setToolTip(song.get("output_dir", ""))
        info_col.addWidget(title)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)

        stems_map: dict[str, str] = song.get("stems", {})
        count_chip = QLabel(f"{len(stems_map)} Stems • {str(song.get('format', 'wav')).upper()}")
        count_chip.setObjectName("metaChip")
        meta_row.addWidget(count_chip)

        if song.get("model"):
            m_chip = QLabel(str(song["model"]))
            m_chip.setObjectName("metaChip")
            meta_row.addWidget(m_chip)

        for k in stems_map.keys():
            c = get_stem_color(k).name()
            dot = QLabel(f"● {get_stem_label(k)}")
            dot.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {c};")
            meta_row.addWidget(dot)

        date_str = _fmt_date(float(song.get("created_at") or 0.0))
        if date_str:
            d_lbl = QLabel(f"•  {date_str}")
            d_lbl.setStyleSheet("font-size: 11px; color: #64748b;")
            meta_row.addWidget(d_lbl)

        meta_row.addStretch()
        info_col.addLayout(meta_row)
        row.addWidget(info_widget, 1)

        folder_btn = QPushButton()
        folder_btn.setIcon(load_local_icon("folder"))
        folder_btn.setIconSize(QSize(15, 15))
        folder_btn.setFixedSize(34, 34)
        folder_btn.setToolTip("Open output folder in Explorer")
        folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        folder_btn.clicked.connect(
            lambda _=False, s=song: _open_in_explorer(Path(s.get("output_dir", "")))
        )
        row.addWidget(folder_btn)

        rm_btn = QPushButton("Remove")
        rm_btn.setObjectName("ghostBtn")
        rm_btn.setToolTip("Remove from library list (keeps audio files on disk)")
        rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rm_btn.clicked.connect(lambda _=False, s=song: self._remove_song_from_list(s))
        row.addWidget(rm_btn)

        open_btn = QPushButton("Open")
        open_btn.setObjectName("primaryBtn")
        open_btn.setFixedSize(82, 34)
        open_btn.setStyleSheet("padding: 0px; font-size: 12px;")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(lambda _=False, s=song: self.open_song(s))
        row.addWidget(open_btn)
        return card

    def _remove_song_from_list(self, song: dict[str, Any]) -> None:
        reply = QMessageBox.question(
            self,
            "Remove from Library",
            f"Remove '{song['title']}' from the library list?\n\n"
            "(Note: The stem files on disk will NOT be deleted.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.songs = self.store.remove_song(song)
            n = len(self.songs)
            self.lib_count_lbl.setText("1 track" if n == 1 else f"{n} tracks")
            self._render_library_cards()

    # -------------------------------------------------------- Drag & Drop + Upload
    def dragEnterEvent(self, event) -> None:
        if DropZoneWidget._extract_audio_paths(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        files = DropZoneWidget._extract_audio_paths(event.mimeData())
        if files:
            event.acceptProposedAction()
            self.open_upload_dialog(files)
        else:
            event.ignore()

    def show_in_app_modal(self, widget: QWidget, *, max_width: int = 680) -> None:
        """Show any widget centered over a blurred snapshot of the current window."""
        self.modal_overlay.show_widget(widget, self.centralWidget(), max_width=max_width)

    def open_upload_dialog(self, initial_files: list[Path] | None = None) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(
                self,
                "Split in Progress",
                "A song is currently splitting in the background. "
                "Wait for it to finish or click Cancel on the Home page first.",
            )
            return

        panel = UploadDialog(
            self.cfg, self.hw, initial_files=initial_files, parent=self.modal_overlay
        )
        panel.cancelled.connect(self.modal_overlay.close_modal)
        panel.accepted.connect(self._on_upload_modal_accepted)
        self.show_in_app_modal(panel, max_width=680)

    def _on_upload_modal_accepted(self, job: SeparationJob) -> None:
        self.modal_overlay.close_modal()
        self._start_background_split(job)

    # --------------------------------------------------------- Background Splitting
    def _start_background_split(self, job: SeparationJob) -> None:
        self.stack.setCurrentIndex(0)
        self.upload_btn.setEnabled(False)

        self.bg_title_lbl.setText("Splitting / rendering in background...")
        self.bg_title_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #22d3ee;")
        self.stage_indicator.set_stage("loading")
        self.progress_bar.setValue(0)
        self.pct_lbl.setText("0%")
        self.eta_lbl.setText("ETA --:--")
        self.status_lbl.setText(f"Preparing {len(job.tracks)} track(s) with {job.model_name} [{job.mode}]...")
        self.cancel_btn.show()
        self.cancel_btn.setEnabled(True)
        self.bg_card.show()

        self.studio_bg_lbl.setText("Rendering in background... 0%")
        self.studio_bg_pill.show()

        self.worker = SeparationWorker(job, self.model_cache, parent=self)
        self.worker.stage_changed.connect(self.stage_indicator.set_stage)
        self.worker.progress_updated.connect(self._on_progress_updated)
        self.worker.log_message.connect(self._append_log)
        self.worker.track_completed.connect(self._on_track_completed)
        self.worker.batch_finished.connect(self._on_batch_finished)
        self.worker.start()

    def cancel_separation(self) -> None:
        if self.worker and self.worker.isRunning():
            self.cancel_btn.setEnabled(False)
            self.status_lbl.setText("Stopping cleanly...")
            self.worker.request_cancel()

    def _on_progress_updated(self, pct: int, status: str, eta: str) -> None:
        p = max(0, min(100, pct))
        self.progress_bar.setValue(p)
        self.pct_lbl.setText(f"{p}%")
        self.status_lbl.setText(status)
        self.eta_lbl.setText(f"ETA {eta}")
        self.studio_bg_lbl.setText(f"Rendering in background... {p}%")

    def _on_track_completed(self, result: dict[str, Any]) -> None:
        saved_record = self.store.upsert_song(result, self._extra_scan_roots())
        self.refresh_library()
        self._append_log(f"Saved '{saved_record['title']}' to library — opening in Studio...")
        self.open_song(saved_record)

    def _on_batch_finished(self, success: bool, summary: str) -> None:
        self.upload_btn.setEnabled(True)
        self.cancel_btn.hide()
        self.studio_bg_pill.hide()

        if success:
            self.progress_bar.setValue(100)
            self.pct_lbl.setText("100%")
            self.eta_lbl.setText("ETA 0:00")
            self.bg_title_lbl.setText("Split complete!")
            self.bg_title_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #34d399;")
            self.status_lbl.setText(summary.splitlines()[0])
            self.refresh_library()
        else:
            is_cancel = "cancelled" in summary.lower()
            self.bg_title_lbl.setText("Cancelled" if is_cancel else "Split failed")
            self.bg_title_lbl.setStyleSheet(
                "font-size: 13px; font-weight: 700; color: #fbbf24;"
                if is_cancel
                else "font-size: 13px; font-weight: 700; color: #fb7185;"
            )
            self.status_lbl.setText(summary.splitlines()[0])
            if not is_cancel:
                QMessageBox.warning(self, "Separation Error", summary)

    # ------------------------------------------------------------ Studio / Mixer
    def open_song(self, song: dict[str, Any]) -> None:
        self.stop_playback()
        self.current_song = song
        self.studio_title_lbl.setText(song["title"])
        stems = song.get("stems", {})
        meta_parts = [f"{len(stems)} Stems", str(song.get("format", "wav")).upper()]
        if song.get("model"):
            meta_parts.append(str(song["model"]))
        self.studio_meta_lbl.setText("•  " + "  •  ".join(meta_parts))

        self._clear_layout_widgets(self.stems_layout)
        loading_lbl = QLabel("Loading waveforms locally...")
        loading_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        loading_lbl.setStyleSheet("color: #8b9bb4; font-size: 13px; padding: 48px;")
        self.stems_layout.addWidget(loading_lbl)
        self.stems_layout.addStretch()

        self.play_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.master_seek.setEnabled(False)
        self.master_seek.setValue(0)
        self.elapsed_lbl.setText("0:00")
        self.duration_lbl.setText("0:00")

        self.stack.setCurrentIndex(1)

        if self.preview_loader and self.preview_loader.isRunning():
            self.preview_loader.terminate()
            self.preview_loader.wait(500)

        self.preview_loader = PreviewLoaderWorker(stems, song["title"], parent=self)
        self.preview_loader.loaded.connect(self._on_preview_loaded)
        self.preview_loader.failed.connect(self._on_preview_failed)
        self.preview_loader.start()

    def _on_preview_failed(self, msg: str) -> None:
        self._append_log(f"Preview load failed: {msg}")
        self._clear_layout_widgets(self.stems_layout)
        err_lbl = QLabel(f"Could not load stems for preview:\n{msg}")
        err_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        err_lbl.setStyleSheet("color: #fb7185; font-size: 13px; padding: 48px;")
        self.stems_layout.addWidget(err_lbl)
        self.stems_layout.addStretch()

    def _on_preview_loaded(
        self, stems_audio: dict[str, Any], sr: int, total_frames: int, title: str
    ) -> None:
        self._clear_layout_widgets(self.stems_layout)
        self.stem_rows.clear()
        self.original_stems_audio = dict(stems_audio)
        self.modified_stems.clear()
        stem_paths = self.current_song.get("stems", {}) if self.current_song else {}

        preferred_order = ("vocals", "drums", "bass", "guitar", "piano", "instrumental", "other")
        ordered_keys = [k for k in preferred_order if k in stems_audio] + [
            k for k in stems_audio.keys() if k not in preferred_order
        ]
        for stem_key in ordered_keys:
            data = stems_audio[stem_key]
            row = StemTrackRow(stem_key, stem_paths.get(stem_key, ""))
            row.wave.set_audio(data)
            row.mix_changed.connect(self._push_live_gains)
            row.seek_requested.connect(self._seek_to_ratio)
            row.reveal_requested.connect(lambda p_str: _open_in_explorer(Path(p_str)))
            row.clarify_requested.connect(self.open_clarify_dialog)
            self.stem_rows[stem_key] = row
            self.stems_layout.addWidget(row)
        self.stems_layout.addStretch()

        self.sample_rate = sr
        self.total_frames = total_frames
        self.engine.load_stems(stems_audio, sr, total_frames)

        self.play_btn.setEnabled(True)
        self.stop_btn.setEnabled(True)
        self.master_seek.setEnabled(True)
        self.master_seek.setValue(0)
        self._update_time_labels(0, total_frames)
        self._push_live_gains()

    def go_home(self) -> None:
        self.stop_playback()
        self.refresh_library()
        self.stack.setCurrentIndex(0)

    def open_clarify_dialog(self, stem_key: str) -> None:
        orig = self.original_stems_audio.get(stem_key)
        if orig is None:
            return
        stem_paths = self.current_song.get("stems", {}) if self.current_song else {}
        dlg = ClarifyDialog(
            stem_key=stem_key,
            orig_audio=orig,
            sample_rate=self.sample_rate,
            source_path=stem_paths.get(stem_key, ""),
            is_modified=stem_key in self.modified_stems,
            parent=self,
        )
        dlg.preview_applied.connect(self._apply_clarified_stem)
        dlg.preview_reverted.connect(self._revert_clarified_stem)
        dlg.exec()

    def _apply_clarified_stem(self, stem_key: str, cleaned: Any) -> None:
        with self.engine.audio_lock:
            if stem_key in self.engine.stem_audio:
                self.engine.stem_audio[stem_key] = cleaned
        self.modified_stems.add(stem_key)
        row = self.stem_rows.get(stem_key)
        if row is not None:
            row.wave.set_audio(cleaned)
            row.set_fx_active(True)
        self._append_log(f"Applied offline Clarify FX preview to '{stem_key}'.")

    def _revert_clarified_stem(self, stem_key: str) -> None:
        orig = self.original_stems_audio.get(stem_key)
        if orig is None:
            return
        with self.engine.audio_lock:
            if stem_key in self.engine.stem_audio:
                self.engine.stem_audio[stem_key] = orig
        self.modified_stems.discard(stem_key)
        row = self.stem_rows.get(stem_key)
        if row is not None:
            row.wave.set_audio(orig)
            row.set_fx_active(False)
        self._append_log(f"Reverted '{stem_key}' to original stem.")

    def _push_live_gains(self) -> None:
        any_solo = any(r.solo_btn.isChecked() for r in self.stem_rows.values())
        gains: dict[str, float] = {}
        for k, row in self.stem_rows.items():
            g = row.gain(any_solo)
            gains[k] = g
            row.set_audible_style(g > 0.0)
        self.engine.set_target_gains(gains)

    def reset_mixer(self) -> None:
        for row in self.stem_rows.values():
            row.mute_btn.setChecked(False)
            row.solo_btn.setChecked(False)
            row.slider.setValue(100)
        self._push_live_gains()

    def toggle_playback(self) -> None:
        if self.engine.is_playing:
            self.engine.pause()
            self.ui_timer.stop()
            self.play_btn.setIcon(load_local_icon("play"))
        else:
            self._push_live_gains()
            ok, err = self.engine.play()
            if not ok:
                QMessageBox.warning(self, "Audio Playback", err)
                return
            self.play_btn.setIcon(load_local_icon("pause"))
            self.ui_timer.start()

    def stop_playback(self) -> None:
        self.engine.stop()
        self.ui_timer.stop()
        self.seeking = False
        self.play_btn.setIcon(load_local_icon("play"))
        self.master_seek.setValue(0)
        for row in self.stem_rows.values():
            row.wave.set_progress(0.0)
        self._update_time_labels(0, self.total_frames)

    def _on_playback_finished(self) -> None:
        self.stop_playback()

    def _seek_to_ratio(self, ratio: float) -> None:
        self.seeking = False
        if self.total_frames <= 0:
            return
        r = max(0.0, min(1.0, float(ratio)))
        frame = int(r * (self.total_frames - 1))
        self.engine.seek_frame(frame)
        self.master_seek.blockSignals(True)
        self.master_seek.setValue(int(r * 1000))
        self.master_seek.blockSignals(False)
        for row in self.stem_rows.values():
            row.wave.set_progress(r)
        self._update_time_labels(frame, self.total_frames)

    def _sync_ui_clock(self) -> None:
        pos, total, playing, sr = self.engine.snapshot()
        if not playing:
            return
        ratio = (pos / total) if total > 0 else 0.0
        if not self.seeking and total > 0:
            self.master_seek.blockSignals(True)
            self.master_seek.setValue(int(ratio * 1000))
            self.master_seek.blockSignals(False)
        for row in self.stem_rows.values():
            row.wave.set_progress(ratio)
        self._update_time_labels(pos, total)

    def _update_time_labels(self, pos: int, total: int) -> None:
        sr = max(1, self.sample_rate)
        self.elapsed_lbl.setText(_fmt_time(pos / sr))
        self.duration_lbl.setText(_fmt_time(total / sr))

    # ------------------------------------------------------------- Folder & Log
    def open_output_folder(self) -> None:
        target = Path(str(self.cfg.get("output_dir") or (Path.home() / "Music")))
        _open_in_explorer(target)

    def open_current_track_folder(self) -> None:
        if self.current_song and self.current_song.get("output_dir"):
            _open_in_explorer(Path(self.current_song["output_dir"]))
        else:
            self.open_output_folder()

    def toggle_log_panel(self) -> None:
        self._set_log_expanded(not self.log_view.isVisible())
        self.cfg["log_expanded"] = self.log_view.isVisible()
        save_config(self.cfg)

    def _set_log_expanded(self, expanded: bool) -> None:
        self.log_view.setVisible(expanded)
        self.clear_log_btn.setVisible(expanded)
        self.log_toggle_btn.setText("▾ Activity Log" if expanded else "▸ Activity Log")

    def _append_log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{ts}] {msg}")
        sb = self.log_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    # --------------------------------------------------------- Resize & Cleanup
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "modal_overlay") and self.modal_overlay.isVisible():
            self.modal_overlay.setGeometry(0, 0, self.width(), self.height())
            self.modal_overlay.card.setMaximumHeight(max(420, self.height() - 56))

    def closeEvent(self, event) -> None:
        if self.worker and self.worker.isRunning():
            pct_text = self.pct_lbl.text().strip() or "0%"
            status_text = self.status_lbl.text().strip()
            detail = f"\n\nCurrent status: {status_text}" if status_text else ""

            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("Separation in Progress")
            box.setText(f"A song is currently under separation ({pct_text}).")
            box.setInformativeText(
                "Closing Offline Stem Studio now will cancel the ongoing separation "
                f"and lose its progress.{detail}\n\n"
                "Do you want to stop separation and close?"
            )
            keep_btn = box.addButton("Keep Running", QMessageBox.ButtonRole.RejectRole)
            stop_btn = box.addButton("Stop && Close", QMessageBox.ButtonRole.DestructiveRole)
            box.setDefaultButton(keep_btn)
            box.setEscapeButton(keep_btn)
            box.exec()

            if box.clickedButton() is not stop_btn:
                event.ignore()
                return

        self.cfg["window_width"] = self.width()
        self.cfg["window_height"] = self.height()
        save_config(self.cfg)
        self.stop_playback()
        if self.worker and self.worker.isRunning():
            self.worker.request_cancel()
            if not self.worker.wait(2500):
                self.worker.terminate()
                self.worker.wait(1000)
        if self.preview_loader and self.preview_loader.isRunning():
            self.preview_loader.wait(500)
        self.model_cache.clear()
        super().closeEvent(event)


# Backwards-compatible alias
AudioStemSplitterWindow = StemStudioWindow