# 🎬 LyraFrame

![License: MIT](https://img.shields.io/badge/License-MIT-8FD8CB.svg)
![Python](https://img.shields.io/badge/Python-3.9%2B-2F7A72.svg)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-1A2230.svg)
![Built By](https://img.shields.io/badge/Lyra%20Intelligence-v1.0.0-8FD8CB.svg)

### **Next-Gen Video Steganography & Binary Vault Suite**

**Hide private files inside everyday videos. Pack any file into lossless visual noise. Split massive archives into ordered video packages.**

*Developed with precision by **Lyra Intelligence***

---

## 🌟 Overview

**LyraFrame** is a modern, calm, dark-themed desktop application built to explore **video as a secure, lossless data carrier**. Designed with a minimalist UI/UX—featuring rounded pill controls, centered layouts, zero unnecessary scrollbars, and a soothing animated progress screen—it brings **bit-level steganography**, **binary visual encoding**, and **multi-part archive splitting** into one unified suite.

Whether you want to discreetly slip a PDF inside a normal video clip without losing its sound, convert a ZIP archive into a standalone black-and-white noise video, or break a large file into a neatly organized folder of ordered video parts—**LyraFrame** handles it with **atomic saves, automatic rollback protection, path-sanitized recovery, and full Pause/Resume/Stop control**.

---

## ✨ Key Features & The 3 Core Modes

### 1. 🔒 Hide in Video *(LSB Video Steganography)*
Hide any private file inside an ordinary carrier video without changing how it looks or sounds.
* **Imperceptible Embedding:** Uses bitwise Least Significant Bit (LSB) modification across RGB channels (`3 bits per pixel`). A color value shift of `1` (e.g., `154 → 155`) is completely invisible to the human eye.
* **Original Audio Preserved:** Automatically extracts and remuxes the original video's audio track (`-c:a copy`) via FFmpeg so sound remains 100% untouched.
* **Mathematically Lossless Output:** Uses lossless RGB/H.264 encoding (`libx264rgb -qp 0`) inside standard `.mp4` containers (or stream-copied `.avi`/`.mkv`) to preserve every hidden bit.
* **Instant Capacity Analyzer:** Calculates and displays exact available storage capacity (in MB) along with video resolution and FPS before you embed.
* **Best For:** Discreetly hiding PDFs, photos, keys, or small ZIP archives inside normal `.mp4`, `.avi`, `.mkv`, or `.mov` clips.

### 2. 🎞 File to Video *(Standalone Binary Packer)*
Transform any digital file into a standalone black-and-white binary grid video—and restore it anytime with a single click.
* **9 Intuitive Quality Presets:** Choose from **`480p Low`**, **`480p Medium`**, **`480p Ultra`**, **`720p Medium`**, **`720p Ultra`**, **`1080p Medium`**, **`1080p Mega`**, **`2K Mega`**, and **`4K Ultimate`**.
* **Live Output Estimator:** Selecting a file instantly populates every preset card with calibrated **estimated output file size (MB)** and **video duration (seconds)** before encoding begins.
* **Auto Block Detection:** Restoring a file requires zero manual configuration—the decoder automatically reads the embedded header to detect the exact block size (`2x2`, `4x4`, or `8x8`).
* **Optimized Lossless Grayscale:** Encodes with `libx264 -qp 0 -pix_fmt yuv444p` to minimize output overhead while keeping every bit 100% intact.
* **Best For:** Converting standalone documents, images, or medium-sized archives into pure visual data videos.

### 3. 📦 Split into Parts *(Multi-Part Large File Engine)*
Built for larger files. Automatically slices massive archives into a neatly organized folder of ordered video parts.
* **Smart Package Generator:** Choose a file, select the number of video parts (`2`, `3`, `5`, `10`, or `20 videos`) using rounded pill controls, and compare presets (`480p Ultra`, `720p Ultra`, `1080p Medium`, `1080p Mega`, `2K Mega`) with **estimated size per video**.
* **Dedicated Output Folders:** Creates a timestamped folder (`LyraFrame_MultiPart_<filename>_<timestamp>/`) containing cleanly numbered parts (`Part_001.mp4`, `Part_002.mp4`, ...).
* **Natural-Order Auto Reconstruction:** Point **Join parts** to the folder, and LyraFrame automatically sorts parts numerically (`Part_2` before `Part_10`), verifies every header, and rebuilds the exact original file.
* **Best For:** Packing large `.zip`, `.rar`, `.iso`, or multi-hundred-MB archives into manageable video chunks.

---

## 🎨 Modern UI/UX Highlights

* **Minimalist Dark Palette:** Deep navy background (`#111722`) paired with soft card surfaces (`#1A2230`), muted slate labels (`#94A3B8`), and calm mint/teal accents (`#8FD8CB` / `#2F7A72`).
* **Custom Vector-Style Icons:** Crisp line icons drawn dynamically via Pillow and cached in memory—no blurry bitmaps or external icon dependencies required.
* **Rounded Pill Controls:** Custom-built segmented pill buttons for smooth mode switching and part-count selection with generous padding.
* **Centered, Scrollbar-Free Layout:** Launches centered on your display with clean, balanced spacing across every screen.
* **Animated Loading Overlay:** Features a rotating progress ring, oscillating equalizer bars, live percentage/elapsed timer, and calming break tips during long encodes.

---

## 🛡️ Reliability & Security Architecture

* **Atomic Commits (Zero Corrupt Files):** LyraFrame never writes directly to your final destination path. All outputs are rendered into isolated temporary files, verified for integrity, and committed only upon completion via `os.replace()`.
* **Automatic Rollback:** If an error occurs, FFmpeg fails, or you cancel mid-way, every temporary file and incomplete video part is immediately deleted.
* **Safe Output Path Handling (`safe_path.py`):** Sanitizes recovered filenames to prevent path traversal issues, strips invalid characters (`:`, `\`, `/`), and automatically appends numbered suffixes (e.g., `file (1).pdf`) so existing files are never accidentally overwritten.
* **Thread-Safe Task Controls (`TaskController`):** Background worker threads paired with `threading.Event` provide responsive **Pause**, **Resume**, and **Stop** controls (including instant termination of active FFmpeg subprocesses).
* **Smart Auto-Naming:** Every exported file is automatically named with its mode and timestamp (e.g., `LyraFrame_Hidden_20261231_140000.mp4` or `LyraFrame_Video_20261231_140500.mp4`).

---

## 📥 Download (Windows `.exe`)

No Python setup needed! Download the latest standalone executable from the [Releases](https://github.com/waruna-dilshan/LyraFrame/releases) page:

1. Download **`LyraFrame.exe`** from the latest release.
2. Ensure **FFmpeg** is installed and added to your system `PATH` (or placed in the same folder as `LyraFrame.exe`).
3. Double-click **`LyraFrame.exe`** to launch.

---

## 🚀 Run from Source

1. **Clone the repository**
   ```bash
   git clone https://github.com/waruna-dilshan/LyraFrame.git
   cd LyraFrame
   ```

2. **Install required dependencies**
   ```bash
   pip install -r requirements.txt
   ```
   *(Or manually: `pip install customtkinter opencv-python numpy imageio-ffmpeg pillow`)*

   > **Note:** `imageio-ffmpeg` automatically bundles a prebuilt FFmpeg binary—no manual FFmpeg installation or PATH configuration is needed when running from source.

3. **Launch the application**
   ```bash
   python main.py
   ```

---

## 📦 Build Standalone `.exe` (PyInstaller)

To compile your own Windows executable:

```bash
pip install pyinstaller

pyinstaller --noconfirm --onefile --windowed --name "LyraFrame" --icon="assets/logo.ico" --add-data "assets;assets" --collect-all customtkinter main.py
```

The compiled executable will be generated at `dist/LyraFrame.exe`.

---

## 📂 Supported File Types

| Direction | Supported Formats |
| :--- | :--- |
| **Files You Can Hide / Pack / Split** | **Any file format** (`.pdf`, `.zip`, `.rar`, `.jpg`, `.jpeg`, `.png`, `.txt`, `.docx`, `.iso`, executables, etc.) |
| **Carrier Videos (Hide in Video)** | `.mp4`, `.avi`, `.mkv`, `.mov` |
| **Output Videos** | Lossless `.mp4` (or `.avi` / `.mkv` matching input in *Hide in Video*) |

---

## 💻 System Requirements

### Minimum Requirements
* **OS:** Windows 10/11 (64-bit), Ubuntu 20.04+, or macOS 12+
* **Python:** Version `3.9` or higher
* **CPU:** Dual-core processor (Intel Core i3 / AMD Ryzen 3 or equivalent)
* **RAM:** `4 GB` minimum (`8 GB` recommended for 1080p/2K/4K processing)
* **Storage:** At least **2×** the estimated output video size in free disk space (for atomic temporary files during processing)

### Recommended Requirements (For Split into Parts & 2K/4K Modes)
* **CPU:** Quad-core or higher (Intel Core i5/i7 or AMD Ryzen 5/7)
* **RAM:** `16 GB`
* **Storage:** Fast NVMe SSD for rapid frame writing and FFmpeg muxing

---

## 🗂️ Project Structure

```text
LyraFrame/
├── assets/
│   ├── logo.png          # App UI & splash logo
│   └── logo.ico          # Windows taskbar & .exe icon
├── main.py               # Application entry point
├── ui.py                 # Modern dark UI, splash screen, pill controls & loading overlay
├── stego_engine.py       # Mode 1: LSB steganography & FFmpeg audio preservation
├── binary_engine.py      # Mode 2: Binary grid video encoder, presets & TaskController
├── multipart_engine.py   # Mode 3: Multi-part package generator, splitter & restorer
├── safe_path.py          # Filename sanitization & non-destructive collision handling
├── requirements.txt      # Python dependencies
├── LICENSE               # MIT License
└── README.md             # Documentation
```

---

## ⚠️ Important Usage & Sharing Notes

* **Avoid Lossy Re-encoding Platforms:** Standard social platforms (YouTube, WhatsApp Video, Instagram) aggressively compress videos using lossy codecs and YUV 4:2:0 subsampling. Uploading a **LyraFrame** video as a normal video stream will destroy the embedded bits.
* **How to Share Safely:** Always transfer generated videos as **uncompressed files/documents** (e.g., Google Drive, Mega, USB drive, Email attachment, Telegram *Send as File*, or WhatsApp *Send as Document*).
* **No Built-in Encryption:** *Hide in Video* conceals data via steganography but does **not** encrypt it. If you need confidentiality, encrypt your file (e.g., password-protected `.zip` or `.7z`) before hiding or packing it.
* **File Size Reality:** Binary noise videos contain maximum-entropy data that standard video codecs cannot shrink smaller than the original file. Output videos from **File to Video** and **Split into Parts** will always be larger than the source file due to lossless block encoding overhead.

---

## 🔮 Roadmap

- [ ] **AES-256-GCM Encryption:** Optional password protection for payloads before embedding or packing.
- [ ] **Reed-Solomon Error Correction:** Forward error correction to help recover data from minor transmission noise.
- [ ] **SHA-256 Integrity Verification:** Automatic checksum badges displayed before packing and after restoring.

---

## 👨‍💻 Author & Credits

**Developed by [Lyra Intelligence](https://github.com/waruna-dilshan)**

*Crafted by Waruna Dilshan — Software Engineering & Cybersecurity Research*

* **GitHub:** [@waruna-dilshan](https://github.com/waruna-dilshan)
* **LinkedIn:** [waruna-dilshan](https://www.linkedin.com/in/waruna-dilshan-3ba510389)

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.