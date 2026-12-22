"""File scanning, duplicate detection and reversible organization."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

CATEGORIES = {
    'Images': {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.bmp', '.heic', '.tiff'},
    'Documents': {'.pdf', '.doc', '.docx', '.txt', '.md', '.rtf', '.odt', '.ppt', '.pptx'},
    'Spreadsheets': {'.csv', '.xls', '.xlsx', '.ods', '.tsv'},
    'Videos': {'.mp4', '.mkv', '.mov', '.avi', '.webm', '.wmv'},
    'Audio': {'.mp3', '.wav', '.flac', '.aac', '.ogg', '.m4a'},
    'Archives': {'.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz'},
    'Code': {'.py', '.js', '.ts', '.html', '.css', '.java', '.c', '.cpp', '.json', '.sql', '.ipynb', '.sh'},
    'Installers': {'.exe', '.msi', '.dmg', '.deb', '.apk'},
}
SKIP = {'desktop.ini', 'thumbs.db', 'autorun.inf'}


def category(path: Path) -> str:
    return next((name for name, suffixes in CATEGORIES.items() if path.suffix.lower() in suffixes), 'Other')


def regular(path: Path) -> bool:
    try:
        s = path.lstat()
        return stat.S_ISREG(s.st_mode) and not (getattr(s, 'st_file_attributes', 0) & 0x406)
    except OSError:
        return False


def files_in(root: Path):
    for path in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
        if not path.name.startswith('.') and path.name.lower() not in SKIP and regular(path):
            yield path


def fingerprint(path: Path) -> tuple[int, int, int, int]:
    s = path.lstat()
    if not regular(path):
        raise OSError(f'Not a regular file: {path}')
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def safe_dir(root: Path, name: str) -> Path:
    path = root / name
    if os.path.lexists(path):
        if path.is_symlink() or not path.is_dir() or path.resolve() != path:
            raise OSError(f'Unsafe destination directory: {path}')
    return path


@dataclass(frozen=True)
class Move:
    source: str
    destination: str
    category: str
    signature: tuple[int, int, int, int]


def plan(root: Path) -> list[Move]:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Choose a folder.')
    reserved: set[str] = set()
    result = []
    for src in files_in(root):
        group = category(src)
        dest_dir = safe_dir(root, group)
        dest = dest_dir / src.name
        n = 1
        while os.path.lexists(dest) or str(dest).casefold() in reserved:
            dest = dest_dir / f'{src.stem} ({n}){src.suffix}'
            n += 1
        reserved.add(str(dest).casefold())
        result.append(Move(str(src), str(dest), group, fingerprint(src)))
    return result


def digest(path: Path) -> str:
    before = fingerprint(path)
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    if fingerprint(path) != before:
        raise OSError(f'File changed while reading: {path}')
    return h.hexdigest()


def duplicates(root: Path) -> tuple[list[list[Path]], list[str]]:
    root = root.resolve(strict=True)
    sizes: dict[int, list[Path]] = {}
    errors = []
    for path in files_in(root):
        try:
            sizes.setdefault(path.stat().st_size, []).append(path)
        except OSError as exc:
            errors.append(str(exc))
    groups = []
    for candidates in sizes.values():
        if len(candidates) < 2:
            continue
        hashes: dict[str, list[Path]] = {}
        for path in candidates:
            try:
                hashes.setdefault(digest(path), []).append(path)
            except OSError as exc:
                errors.append(f'{path.name}: {exc}')
        groups.extend(group for group in hashes.values() if len(group) > 1)
    return groups, errors


def move_exclusive(src: Path, dest: Path, expected: tuple) -> None:
    # A hard link creates the destination atomically without overwriting anything.
    # Only remove the source directory entry after the new link exists.
    if fingerprint(src) != tuple(expected):
        raise OSError(f'File changed since preview: {src.name}')
    if os.path.lexists(dest):
        raise FileExistsError(f'Destination already exists: {dest}')
    os.link(src, dest, follow_symlinks=False)
    try:
        if fingerprint(src) != tuple(expected) or fingerprint(dest) != tuple(expected):
            raise OSError('File changed during move; both paths retained for safety.')
        src.unlink()
    except OSError:
        # Keep both links if a move cannot finish; never discard a potentially changed file.
        raise


def save_journal(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'{path.name}.{uuid.uuid4().hex}.tmp')
    try:
        with tmp.open('x', encoding='utf-8') as f:
            json.dump(entries, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def execute(root: Path, moves: list[Move], journal: Path) -> tuple[int, list[str]]:
    root = root.resolve(strict=True)
    if journal.exists():
        raise FileExistsError('Undo journal already exists.')
    entries = []
    errors = []
    count = 0
    for move in moves:
        src, dest = Path(move.source), Path(move.destination)
        try:
            if src.parent != root or dest.parent != safe_dir(root, move.category):
                raise OSError('Move is outside selected folder.')
            if move.category not in {*CATEGORIES, 'Other'} or category(src) != move.category:
                raise OSError('Invalid category.')
            dest.parent.mkdir(exist_ok=True)
            safe_dir(root, move.category)
            # Record intent before touching the source; pending entries can be recovered after a crash.
            entry = {**asdict(move), 'state': 'pending'}
            entries.append(entry)
            save_journal(journal, entries)
            move_exclusive(src, dest, move.signature)
            entry['state'] = 'moved'
            count += 1
            save_journal(journal, entries)
        except OSError as exc:
            errors.append(f'{src.name}: {exc}')
    return count, errors


def undo(journal: Path) -> tuple[int, list[str]]:
    entries = json.loads(journal.read_text(encoding='utf-8'))
    errors = []
    count = 0
    for entry in reversed(entries):
        if entry['state'] not in {'pending', 'moved'}:
            continue
        src, dest = Path(entry['source']), Path(entry['destination'])
        try:
            if not src.parent.is_dir() or src.parent.resolve() != src.parent or dest.parent != safe_dir(src.parent, entry['category']):
                raise OSError('Folder structure changed.')
            if os.path.lexists(src):
                if entry['state'] == 'pending' and not os.path.lexists(dest):
                    entry['state'] = 'skipped'
                    save_journal(journal, entries)
                    continue
                raise FileExistsError('Original path is occupied; no files changed.')
            move_exclusive(dest, src, tuple(entry['signature']))
            entry['state'] = 'undone'
            count += 1
            save_journal(journal, entries)
        except OSError as exc:
            errors.append(f'{dest.name}: {exc}')
    return count, errors
