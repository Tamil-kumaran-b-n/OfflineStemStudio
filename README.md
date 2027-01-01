# Offline Stem Studio — 100% Offline Audio Stem Splitter (Windows 10/11)

A sleek, dark, DAW-inspired Windows desktop application powered by **Meta's Demucs (`htdemucs` family)** and **PySide6 (Qt 6)**. Designed for **zero runtime internet access**, low memory overhead, and instant local stem preview.

---

## Project Structure

```text
Audio Spliter Project/
├── main.py                      # Offline bootstrap + HiDPI launcher + CLI "Open With" support
├── requirements.txt             # Python dependencies
├── config.json                  # Auto-created local preferences (remembers folder, model, mode)
├── run.bat                      # One-click offline launcher
├── download_models_once.bat     # One-time online helper to download Demucs models into ./models
├── prepare_offline_deps.bat     # One-time online helper to download ./wheels for air-gapped install
├── build_exe.bat                # PyInstaller portable .exe folder builder (--onedir)
├── bin/                         # Local ffmpeg.exe & ffprobe.exe (no system PATH required)
├── models/                      # Local Demucs weights (htdemucs/, htdemucs_ft/, htdemucs_6s/)
├── assets/                      # Bundled local SVG icons & app_icon.ico (zero CDNs/web fonts)
├── core/
│   ├── env.py                   # Strict offline env vars, paths, config.json helpers
│   ├── hardware.py              # CUDA GPU / CPU detection & thread control
│   ├── models.py                # Zero-network model discovery, verification & in-memory cache
│   └── constants.py             # Stem colors, modes, presets, output formats
├── audio/
│   └── engine.py                # Real-time multi-stem mixer (2, 4, or 6 stems)
├── workers/
│   ├── separation_worker.py     # Background QThread (Demucs + ETA + cancel + WAV/MP3/FLAC)
│   └── preview_loader.py        # Async stem waveform/audio loader for lag-free preview
├── ui/
│   ├── main_window.py           # Single-screen studio UI
│   ├── widgets.py               # Drop zone, stage pills, stem mixer rows
│   ├── waveform_widget.py       # Interactive seekable waveform bar
│   └── theme.py                 # Dark DAW stylesheet (local system fonts only)
└── scripts/
    ├── download_models.py       # Downloads flat portable safetensors folders into ./models
    └── make_icon.py             # Local Windows .ico generator
```

---

## A. Preparing the Offline Bundle (On an Internet-Connected PC)

1. **Install Python 3.12 (64-bit)** on the online Windows PC (check *"Add Python to PATH"*).
2. **Create `.venv` and download the offline wheelhouse**:
   - Double-click **`prepare_offline_deps.bat`**.
   - Choose **`1`** for CPU-only (works on any PC, smaller download) or **`2`** for NVIDIA CUDA 12.4 GPU acceleration.
   - All `.whl` packages (including `PyInstaller`) are saved into `./wheels/`.
3. **Install dependencies into `.venv`** (if you haven't already):
   ```bat
   python -m venv .venv
   .venv\Scripts\pip install --no-index --find-links=./wheels -r requirements.txt
   ```
4. **Download Demucs models ONCE into `./models/`**:
   - Double-click **`download_models_once.bat`**.
   - This saves portable, symlink-free folders:
     - `./models/htdemucs/` (`htdemucs.yaml` + `955717e8.safetensors`, ~80 MB)
     - `./models/htdemucs_ft/` (`htdemucs_ft.yaml` + 4 `.safetensors`, ~320 MB)
     - `./models/htdemucs_6s/` (`htdemucs_6s.yaml` + `5c90dfd2.safetensors`, ~80 MB)
   - If models are already in your HuggingFace cache (`%USERPROFILE%\.cache\huggingface\hub`), the script copies them automatically instead of re-downloading.
5. **Place `ffmpeg.exe` and `ffprobe.exe` in `./bin/`**:
   - Copy `ffmpeg.exe` and `ffprobe.exe` (static Windows build) directly into `./bin/`.
   - *(Note: `.wav`, `.mp3`, `.flac`, and `.ogg` work natively even without ffmpeg via `sphn`/`soundfile`/`lameenc`, while `./bin/ffmpeg.exe` adds support for `.m4a`, `.aac`, `.wma`, etc.)*
6. **(Optional) Build a standalone portable `.exe` folder**:
   - Double-click **`build_exe.bat`**.
   - Output is created in `dist\OfflineStemStudio\` with `OfflineStemStudio.exe` and adjacent editable `models\` and `bin\` folders.

---

## B. Running on a 100% Offline (Air-Gapped) Windows 10/11 PC

### Option 1 — Portable EXE Folder (Easiest)
1. Copy `dist\OfflineStemStudio\` onto the offline PC (e.g., via USB drive).
2. Double-click **`OfflineStemStudio.exe`**.
3. No Python, no internet, and no system `PATH` changes required!
4. To add/swap models later, just drop model folders into the adjacent `models\` folder and click **Rescan Models**.

### Option 2 — Running from Source with Local Wheelhouse
1. Copy the entire project folder (including `./wheels/`, `./models/`, and `./bin/`) to the offline PC.
2. Install Python 3.12 from an offline installer, then open Command Prompt in the project folder:
   ```bat
   python -m venv .venv
   .venv\Scripts\pip install --no-index --find-links=./wheels -r requirements.txt
   ```
3. Double-click **`run.bat`** anytime to launch!

---

## Tips & Features

- **Drag & Drop / "Open With":** Drop audio files (or entire folders) onto the window, or drag a song directly onto `run.bat` / `OfflineStemStudio.exe`.
- **Fast / Low RAM Mode (CPU PCs):** Select **Fast / Low RAM** (`shifts=0`, smaller chunk size) and adjust **Threads** so the PC stays snappy during splitting.
- **Batch Processing:** Queue multiple tracks — the selected Demucs model stays cached in memory between tracks so weights aren't reloaded.
- **2-Stem / 4-Stem / 6-Stem:**
  - **2-Stem** creates `vocals` + exact `instrumental` mix.
  - **4-Stem** creates `vocals`, `drums`, `bass`, `other`.
  - **6-Stem** (requires `htdemucs_6s`) extracts `vocals`, `drums`, `bass`, `guitar`, `piano`, `other`.
- **Instant Local Preview:** Every separated track loads into the built-in mixer with interactive waveforms, click/drag seeking, **Mute (M)** / **Solo (S)** toggles, volume sliders (0–150%), and one-click **Show in Explorer**.
