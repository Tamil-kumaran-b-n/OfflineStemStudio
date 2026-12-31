APP_STYLESHEET = """
QMainWindow, QDialog, QWidget#rootCanvas {
    background: #0a0d13;
    color: #e6edf7;
    font-family: "Segoe UI", system-ui, sans-serif;
    font-size: 13px;
}

QWidget#scrollContent {
    background: transparent;
}

QLabel {
    background: transparent;
    border: none;
    color: #e6edf7;
    font-family: "Segoe UI", system-ui, sans-serif;
    font-size: 13px;
}

QLabel#appTitle {
    font-size: 18px;
    font-weight: 700;
    color: #f8fafc;
    letter-spacing: -0.2px;
}

QLabel#appSubtitle {
    font-size: 11px;
    color: #7b8aa3;
}

QLabel#sectionTitle {
    font-size: 11px;
    font-weight: 700;
    color: #8b9bb4;
    letter-spacing: 0.7px;
}

QLabel#mutedText {
    font-size: 12px;
    color: #8b9bb4;
}

QLabel#warningText {
    font-size: 11px;
    color: #fbbf24;
    background: rgba(245, 158, 11, 0.10);
    border: 1px solid rgba(245, 158, 11, 0.30);
    border-radius: 8px;
    padding: 6px 8px;
}

QLabel#offlineBadge {
    font-size: 11px;
    font-weight: 700;
    color: #34d399;
    background: rgba(16, 185, 129, 0.12);
    border: 1px solid rgba(16, 185, 129, 0.35);
    border-radius: 12px;
    padding: 4px 10px;
}

QLabel#deviceBadge[cuda="true"] {
    font-size: 11px;
    font-weight: 700;
    color: #22d3ee;
    background: rgba(34, 211, 238, 0.12);
    border: 1px solid rgba(34, 211, 238, 0.38);
    border-radius: 12px;
    padding: 4px 10px;
}

QLabel#deviceBadge[cuda="false"] {
    font-size: 11px;
    font-weight: 600;
    color: #cbd5e1;
    background: #171d29;
    border: 1px solid #2b3548;
    border-radius: 12px;
    padding: 4px 10px;
}

QFrame#headerBar {
    background: #0f141d;
    border-bottom: 1px solid #1e2736;
}

QFrame#transportBar {
    background: #0e131d;
    border: 1px solid #1e283b;
    border-radius: 10px;
}

QFrame#card {
    background: #121722;
    border: 1px solid #1f293b;
    border-radius: 12px;
}

QFrame#uploadHeroCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #111827, stop:1 #0f1c2b);
    border: 1px dashed #2e4361;
    border-radius: 14px;
}

QFrame#uploadHeroCard[dragActive="true"] {
    background: rgba(34, 211, 238, 0.10);
    border: 1.5px dashed #22d3ee;
}

QFrame#libraryCard {
    background: #131926;
    border: 1px solid #202a3d;
    border-radius: 12px;
}

QFrame#libraryCard:hover {
    background: #172031;
    border-color: #2f405c;
}

QFrame#bgJobPill {
    background: rgba(34, 211, 238, 0.10);
    border: 1px solid rgba(34, 211, 238, 0.35);
    border-radius: 12px;
}

QLabel#metaChip {
    font-size: 11px;
    font-weight: 600;
    color: #9fb0c8;
    background: #1a2333;
    border: 1px solid #28354c;
    border-radius: 6px;
    padding: 2px 7px;
}

QFrame#stemRowCard {
    background: #161d2b;
    border: 1px solid #232f44;
    border-radius: 10px;
}

QFrame#stemRowCard[muted="true"] {
    background: #111621;
    border: 1px solid #1c2434;
}

QFrame#dropZone {
    background: #101621;
    border: 1.5px dashed #2e3d57;
    border-radius: 12px;
}

QFrame#dropZone[dragActive="true"] {
    background: rgba(34, 211, 238, 0.08);
    border: 1.5px dashed #22d3ee;
}

QLabel#stagePill {
    font-size: 11px;
    font-weight: 600;
    color: #64748b;
    background: #161d2a;
    border: 1px solid #222c3f;
    border-radius: 10px;
    padding: 4px 10px;
}

QLabel#stagePill[state="active"] {
    color: #22d3ee;
    background: rgba(34, 211, 238, 0.14);
    border: 1px solid rgba(34, 211, 238, 0.55);
}

QLabel#stagePill[state="done"] {
    color: #34d399;
    background: rgba(16, 185, 129, 0.14);
    border: 1px solid rgba(16, 185, 129, 0.45);
}

QLabel#stagePill[state="error"] {
    color: #fb7185;
    background: rgba(244, 63, 94, 0.14);
    border: 1px solid rgba(244, 63, 94, 0.45);
}

QPushButton {
    background: #1b2332;
    color: #e6edf7;
    border: 1px solid #2b374e;
    border-radius: 8px;
    padding: 7px 12px;
    font-weight: 600;
}

QPushButton:hover {
    background: #243044;
    border-color: #3b4b68;
}

QPushButton:pressed {
    background: #18202e;
}

QPushButton:disabled {
    background: #141923;
    color: #536076;
    border-color: #1f2735;
}

QPushButton#primaryBtn {
    background: #0891b2;
    color: #f8fafc;
    border: 1px solid #22d3ee;
    border-radius: 9px;
    padding: 10px 16px;
    font-size: 13px;
    font-weight: 700;
}

QPushButton#primaryBtn:hover {
    background: #06b6d4;
}

QPushButton#primaryBtn:pressed {
    background: #0e7490;
}

QPushButton#primaryBtn:disabled {
    background: #182433;
    color: #566a82;
    border-color: #223045;
}

QPushButton#dangerBtn {
    background: rgba(244, 63, 94, 0.14);
    color: #fda4af;
    border: 1px solid rgba(244, 63, 94, 0.45);
    border-radius: 9px;
    padding: 10px 16px;
    font-weight: 700;
}

QPushButton#dangerBtn:hover {
    background: rgba(244, 63, 94, 0.24);
}

QPushButton#segmentBtn {
    background: #161d2a;
    color: #9fb0c8;
    border: 1px solid #253147;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#segmentBtn:hover {
    background: #1f2839;
    color: #f1f5f9;
}

QPushButton#segmentBtn:checked {
    background: rgba(34, 211, 238, 0.16);
    color: #67e8f9;
    border: 1px solid #22d3ee;
}

QPushButton#segmentBtn:disabled {
    background: #121721;
    color: #455066;
    border-color: #1c2433;
}

QPushButton#muteBtn, QPushButton#soloBtn {
    padding: 0px;
    font-size: 11px;
    font-weight: 700;
    border-radius: 6px;
    background: #1d2637;
    border: 1px solid #2e3b52;
    color: #9fb0c8;
}

QPushButton#muteBtn:hover, QPushButton#soloBtn:hover {
    background: #28344b;
    color: #f8fafc;
}

QPushButton#muteBtn:checked {
    background: #e11d48;
    border-color: #fb7185;
    color: #ffffff;
}

QPushButton#soloBtn:checked {
    background: #d97706;
    border-color: #fbbf24;
    color: #0b0e14;
}

QPushButton#playBtn {
    background: #22d3ee;
    border: 1px solid #67e8f9;
    border-radius: 20px;
    padding: 0px;
}

QPushButton#playBtn:hover {
    background: #67e8f9;
}

QPushButton#playBtn:disabled {
    background: #1a2333;
    border-color: #263349;
}

QPushButton#ghostBtn {
    background: transparent;
    border: 1px solid transparent;
    color: #94a3b8;
    padding: 4px 8px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#ghostBtn:hover {
    background: #1b2332;
    border-color: #28344b;
    color: #f1f5f9;
}

QComboBox, QSpinBox, QLineEdit {
    background: #0f141e;
    color: #eef2f7;
    border: 1px solid #273349;
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: #0891b2;
}

QComboBox:hover, QSpinBox:hover, QLineEdit:hover {
    border-color: #3a4c6b;
}

QComboBox:focus, QSpinBox:focus, QLineEdit:focus {
    border-color: #22d3ee;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background: #141b27;
    color: #eef2f7;
    border: 1px solid #2d3b54;
    selection-background-color: #0e7490;
    selection-color: #ffffff;
    outline: none;
    padding: 4px;
}

QListWidget {
    background: #0e131c;
    border: 1px solid #1f293b;
    border-radius: 8px;
    padding: 4px;
    outline: none;
}

QListWidget::item {
    border-radius: 6px;
    padding: 5px 8px;
    margin: 1px 0px;
    color: #dbe4f2;
}

QListWidget::item:hover {
    background: #182130;
}

QListWidget::item:selected {
    background: #1c293d;
    color: #67e8f9;
}

QProgressBar {
    background: #0f141d;
    border: 1px solid #232f44;
    border-radius: 7px;
    min-height: 14px;
    max-height: 14px;
    text-align: center;
    color: transparent;
}

QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #0891b2, stop:0.6 #22d3ee, stop:1 #34d399);
    border-radius: 6px;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #273247;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #22d3ee;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    background: #f8fafc;
    border: 2px solid #22d3ee;
}

QSlider::handle:horizontal:hover {
    background: #22d3ee;
}

QPlainTextEdit#logView {
    background: #0a0e14;
    color: #9fb0c8;
    border: 1px solid #1f293b;
    border-radius: 8px;
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 11px;
    padding: 6px;
}

QCheckBox {
    color: #b4c2d8;
    spacing: 7px;
    font-size: 12px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #354562;
    background: #0f141e;
}

QCheckBox::indicator:checked {
    background: #0891b2;
    border-color: #22d3ee;
}

QScrollArea {
    background: transparent;
    border: none;
}

QScrollArea > QWidget > QWidget {
    background: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: #263248;
    border-radius: 4px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background: #364766;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}

QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 2px;
}

QScrollBar::handle:horizontal {
    background: #263248;
    border-radius: 4px;
    min-width: 28px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
    width: 0px;
}

QToolTip {
    background: #1a2333;
    color: #f1f5f9;
    border: 1px solid #33435e;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 11px;
}
"""
