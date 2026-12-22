# FileFlow — Smart File Organizer

A local Python desktop application that organizes a folder by file type, previews changes before applying them, identifies duplicate content, and restores previously moved files using an undo journal.

## Features

- Tkinter desktop interface with a folder picker and preview table
- Nine categories (images, documents, spreadsheets, videos, audio, archives, code, installers and other)
- SHA-256 duplicate detection, with a file-size prefilter
- No automatic deletion of duplicate files
- Collision-safe destination naming and protection against overwriting existing files
- Persistent undo journals; modified files and occupied original paths are not overwritten
- Background worker thread for scanning and moving files
- Automated unit tests for the core engine

## Run locally

Requires Python 3.10+ with Tkinter and a local filesystem supporting hard links (e.g. NTFS on Windows or ext4 on Linux). No pip packages are required.

```bash
python app.py
```

On Windows, `py app.py` also works. If Tkinter is not present on Linux, install your distribution's Python Tk package (for example `python3-tk` on Debian/Ubuntu). To check Tkinter, run `python -m tkinter`.

## Try the demo safely

```bash
python demo.py
python app.py
```

The demo creates a new temporary folder and prints its path. Choose that folder inside FileFlow, then click **Find duplicates** or **Preview organization**. Click **Organize selected folder** only after reviewing the preview, and use **Undo a batch** to restore files. The demo never touches your existing files.

## Example

```text
Before                         After
sample-folder/                 sample-folder/
  holiday.jpg                   Images/holiday.jpg
  notes.txt                     Documents/notes.txt
  report.pdf                    Documents/report.pdf
  budget.csv                    Spreadsheets/budget.csv
  script.py                     Code/script.py
```

## Architecture

```text
app.py (Tkinter UI)
    |  background worker + queue
organizer.py (core engine)
    |-- classify + preview
    |-- size filter + SHA-256 hashing
    |-- exclusive moves + undo journal
    `-- local filesystem
```

| File | Purpose |
| --- | --- |
| `app.py` | Desktop interface and background task management |
| `organizer.py` | Classification, duplicate detection, move and undo logic |
| `demo.py` | Creates harmless sample files in a new temporary directory |
| `tests/test_organizer.py` | Core engine tests using temporary folders |

## Tests

```bash
python -m unittest discover -s tests -v
```

## Safety and limitations

- Start with the demo or a backed-up personal folder, not your entire drive, OS, project or application directory.
- Only visible regular files directly inside the chosen folder are processed. Existing subfolders are not scanned recursively. On Windows, hidden, system and reparse-point files are excluded. Symlink destinations are rejected.
- Organization uses a hard-link creation followed by removal of the original directory entry. This avoids overwriting an existing destination. Unsupported filesystems (including many FAT/exFAT drives) report an error rather than falling back to an unsafe move.
- Files should not be edited or moved by other programs during an operation. A failed/interrupted move can leave both names pointing to the same content; inspect any reported issues before retrying.
- Undo records are stored locally in `%LOCALAPPDATA%/SmartFileOrganizer/history` on Windows, or `~/.local/share/SmartFileOrganizer/history` otherwise. They contain local paths and file metadata; do not publish them or share untrusted journals. Undo restores file paths, not empty category folders. If a file has been edited after organization, undo refuses to move it automatically.
- Classification is extension-based, not AI or content recognition. Duplicate detection reports matching content, not which copy should be kept.
- No network requests, account, analytics or cloud storage. The app is not a backup tool.

## Future improvements

- Configurable file type rules
- Optional recursive scanning and filters
- File activity dashboard
- Packaging into a desktop executable
- Automated GUI tests

## Resume description (adapt to your actual contributions)

Python desktop utility for preview-based file organization, SHA-256 duplicate detection, collision-safe file operations and persistent undo, with Tkinter and automated core-engine tests.
