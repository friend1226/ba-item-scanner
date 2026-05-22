# Gemini Project Context: BA Item Scanner

This project is an OCR-based inventory and student progression tracker for the game Blue Archive (PC, 16:9). It automates the process of scanning in-game items and student data, storing them in a local SQLite database for tracking and export.

## Project Identity
- **Goal:** Automate inventory and student material tracking via screen capture and OCR.
- **Core Tech:** Python 3.x, `easyocr`, `opencv-python`, `windows-capture`, `sqlite3`, `pynput`, `rapidfuzz`.
- **Operating System:** Windows (required for `windows-capture`).
- **Target Resolution:** 16:9 aspect ratio (coordinates are normalized).

## Architecture & Directory Layout
- `main.py`: Entry point for CLI and Global Hotkey listener.
- `scanner/`: Core scanning logic.
    - `capture.py`: Screen capture and mouse automation (grid clicking/scrolling).
    - `ocr.py`: EasyOCR wrapper and image preprocessing.
    - `matcher.py`: Multi-tier matching (Fuzzy String & Icon Template matching).
    - `db.py`: SQLite persistence (`items.db`).
    - `config.py`: Normalized coordinates, OCR thresholds, and automation timings.
    - `student.py`: Logic for scanning student profiles (stars, levels, skills).
- `data/`: Source of truth for item and student metadata.
    - `names.json`: Item and equipment catalog (IDs, names, icons).
    - `students_materials.json`: Student enhancement requirements.
    - `icon_cache.npz`: Compressed cache for icon template matching.
- `tools/data_editor/`: Tkinter-based GUI for managing `data/` JSON files.
- `temp/`: Utility scripts for data extraction and maintenance.

## Core Architectural Constraints

### Data Integrity & ID Mapping
- **ID Collision:** `names.json` contains overlapping ID ranges for Items and Equipment (3xxx/4xxx).
    - **Rule:** Use `loader.build_named_id_map()` for BD/Note name resolution (filters to item category).
    - **Rule:** `loader.build_id_map()` is for general mapping (includes equipment) and must NOT be used for BD/Note name resolution to avoid collisions.
- **Persistence:** Avoid manual edits to `students_materials.json`. Use the Data Editor or `temp/extract_students.py`.

### Domain Logic (`tools/data_editor/rules.py`)
- **School ID Tiers:** BD base (3x00) -> Note base (BD+1000).
- **Material Sorting:**
    - Skills (EX/Normal): BD/Note (T4->T1) -> Main Ouparts (T4->T1) -> Sub Ouparts (T4->T1).
    - Gear (Exception): Special Item (5xxx) -> Main Ouparts T1 -> Main Ouparts T2 (**Ascending**).
- **Anomalies:**
    - **ETC Students:** (e.g., Hatsune Miku) Bypass school rules; raw pass-through via `ETCStudentInputs`.
    - **L10 Tactical Books:** Hardcoded special case (id=None, name="전술교본").

### OCR & Matching Strategy
- **Coordinates:** Defined as normalized floats (0.0-1.0) relative to a 16:9 aspect ratio in `config.py`.
- **Multi-tier Matching:**
    1. **Raw OCR:** Initial extraction.
    2. **Fuzzy String Matching:** Corrects OCR errors using `rapidfuzz` against `names.json`.
    3. **Icon Template Matching:** Fallback/Validation using captured icons against the reference library.
- **GPU Acceleration:** Auto-detected; use `--no-gpu` to force CPU.

## Building and Running

### Prerequisites
```bash
pip install -r requirements.txt
```

### Common Commands
- **Interactive Scan:** `python main.py` (Starts hotkey listener).
- **Batch Scan:** `python main.py --pages 5` (Scan specific number of pages).
- **Export Data:** `python main.py --export both` (Generates CSV and Excel).
- **Data Editor:** `python -m tools.data_editor`.
- **Debug Mode:** `python main.py --debug` (Saves cropped images to `debug/`).

### Global Hotkeys (Active during `main.py`)
- `\` : Start multi-page inventory scan.
- `/` : Perform a single-frame test scan (no DB save).
- `p` : Scan current student profile.
- `Backspace` : Exit the program.

## Development Conventions
- **Normalized Coordinates:** When adjusting ROI (Regions of Interest), always use normalized coordinates calculated as `coord / resolution`.
- **Image Preprocessing:** OCR performance depends heavily on `ocr.py`'s preprocessing (grayscale, scaling, thresholding).
- **Code Review Graph:** Always use `code-review-graph` tools (if available) to analyze impact radius when modifying `rules.py` or JSON schemas.
- **Testing:** Use `--once` or `/` hotkey for rapid iteration on OCR/Coordinate changes. Verify against `debug/` output images.
