"""Tkinter interface for Smart File Organizer."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4

from organizer import plan, duplicates, execute, undo

HISTORY = Path(os.getenv('LOCALAPPDATA') or Path.home() / '.local' / 'share') / 'SmartFileOrganizer' / 'history'


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('FileFlow | Smart File Organizer')
        self.geometry('940x620')
        self.minsize(700, 480)
        self.configure(bg='#eef2f7')
        self.root_path = None
        self.moves = []
        self.busy = False
        self.results = queue.Queue()
        self.folder_text = tk.StringVar(value='Choose a folder to get started')
        self.status = tk.StringVar(value='Ready • No files changed until you confirm.')
        self.summary = tk.StringVar(value='0 files planned')
        self._build()
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.after(100, self.poll)

    def _build(self):
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('TButton', padding=(12, 8), font=('Segoe UI', 10))
        style.configure('Treeview', rowheight=29, font=('Segoe UI', 10), background='white', fieldbackground='white')
        style.configure('Treeview.Heading', font=('Segoe UI', 10, 'bold'), padding=7)
        header = tk.Frame(self, bg='#17283e', padx=24, pady=18)
        header.pack(fill='x')
        tk.Label(header, text='FileFlow', font=('Segoe UI', 25, 'bold'), fg='white', bg='#17283e').pack(anchor='w')
        tk.Label(header, text='SMART FILE ORGANIZER  /  Preview, organize, and find duplicates', font=('Segoe UI', 10), fg='#c5d5e7', bg='#17283e').pack(anchor='w')
        body = ttk.Frame(self, padding=18)
        body.pack(fill='both', expand=True)
        top = ttk.Frame(body)
        top.pack(fill='x', pady=(0, 12))
        self.choose_btn = ttk.Button(top, text='Choose folder', command=self.choose)
        self.choose_btn.pack(side='left')
        ttk.Label(top, textvariable=self.folder_text, wraplength=650).pack(side='left', padx=12, fill='x', expand=True)
        actions = ttk.Frame(body)
        actions.pack(fill='x', pady=(0, 12))
        self.scan_btn = ttk.Button(actions, text='Preview organization', command=self.scan)
        self.dup_btn = ttk.Button(actions, text='Find duplicates', command=self.scan_duplicates)
        self.move_btn = ttk.Button(actions, text='Organize selected folder', command=self.organize)
        self.undo_btn = ttk.Button(actions, text='Undo a batch', command=self.undo_batch)
        for button in (self.scan_btn, self.dup_btn, self.move_btn, self.undo_btn):
            button.pack(side='left', padx=(0, 6))
        ttk.Label(body, textvariable=self.summary, font=('Segoe UI', 13, 'bold')).pack(anchor='w', pady=(0, 8))
        table_frame = ttk.Frame(body)
        table_frame.pack(fill='both', expand=True)
        self.table = ttk.Treeview(table_frame, columns=('file', 'category', 'detail'), show='headings')
        for key, label, width in [('file', 'File', 290), ('category', 'Category / group', 150), ('detail', 'Planned destination / size', 370)]:
            self.table.heading(key, text=label)
            self.table.column(key, width=width, minwidth=90)
        scroll = ttk.Scrollbar(table_frame, orient='vertical', command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        ttk.Label(body, textvariable=self.status, wraplength=850).pack(anchor='w', pady=(12, 0))
        self.refresh_buttons()

    def refresh_buttons(self):
        for btn, allowed in [(self.choose_btn, True), (self.scan_btn, self.root_path is not None), (self.dup_btn, self.root_path is not None), (self.move_btn, bool(self.moves)), (self.undo_btn, True)]:
            btn.configure(state='normal' if allowed and not self.busy else 'disabled')

    def choose(self):
        name = filedialog.askdirectory(title='Choose a personal folder to organize')
        if not name:
            return
        self.root_path = Path(name).resolve()
        self.folder_text.set(str(self.root_path))
        self.moves = []
        self.clear()
        self.summary.set('Ready to preview')
        self.status.set('Only regular files directly inside this folder are scanned.')
        self.refresh_buttons()

    def clear(self):
        self.table.delete(*self.table.get_children())

    def task(self, label, work, callback):
        self.busy = True
        self.status.set(label)
        self.refresh_buttons()
        def worker():
            try:
                self.results.put((callback, work(), None))
            except Exception as exc:
                self.results.put((callback, None, exc))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            callback, value, error = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            if error:
                self.status.set('Operation failed. See details.')
                messagebox.showerror('FileFlow', str(error))
            else:
                callback(value)
            self.refresh_buttons()
        self.after(100, self.poll)

    def scan(self):
        self.moves = []
        self.task('Scanning folder…', lambda: plan(self.root_path), self.show_plan)

    def show_plan(self, moves):
        self.moves = moves
        self.clear()
        for move in moves:
            self.table.insert('', 'end', values=(Path(move.source).name, move.category, str(Path(move.destination).relative_to(self.root_path))))
        self.summary.set(f'{len(moves)} files planned • {len({m.category for m in moves})} categories')
        self.status.set('Preview only. Existing files will not be overwritten.')

    def scan_duplicates(self):
        self.moves = []
        self.task('Checking file sizes and SHA-256 hashes…', lambda: duplicates(self.root_path), self.show_duplicates)

    def show_duplicates(self, value):
        groups, errors = value
        self.clear()
        for i, group in enumerate(groups, 1):
            for path in group:
                self.table.insert('', 'end', values=(path.name, f'Group {i}', str(path)))
        self.summary.set(f'{len(groups)} duplicate groups • {sum(map(len, groups))} matching files')
        self.status.set('Read-only scan. No duplicates are deleted.')
        if errors:
            messagebox.showwarning('Some files could not be read', '\n'.join(errors[:15]))

    def organize(self):
        if not messagebox.askyesno('Confirm organization', f'Move {len(self.moves)} files into category folders?\n\nUse a personal folder, not a system or application folder. An undo journal will be saved.'):
            return
        root, moves = self.root_path, self.moves[:]
        self.moves = []
        journal = HISTORY / f'{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.json'
        self.task('Organizing files…', lambda: execute(root, moves, journal), lambda result: self.show_result(result, 'Moved'))

    def show_result(self, result, verb):
        count, errors = result
        self.clear()
        self.moves = []
        self.summary.set(f'{verb} {count} files • {len(errors)} issues')
        self.status.set('Done. Preview again to refresh the folder.')
        for error in errors:
            self.table.insert('', 'end', values=('Issue', '', error))
        if errors:
            messagebox.showwarning('Completed with issues', '\n'.join(errors[:10]))

    def undo_batch(self):
        HISTORY.mkdir(parents=True, exist_ok=True)
        journal = filedialog.askopenfilename(title='Choose an undo journal (newest timestamp = latest batch)', initialdir=HISTORY, filetypes=[('Undo journal', '*.json')])
        if journal and messagebox.askyesno('Undo batch', 'Restore files to their original paths? Existing files will not be overwritten.'):
            self.task('Restoring files…', lambda: undo(Path(journal)), lambda result: self.show_result(result, 'Restored'))

    def close(self):
        if self.busy:
            messagebox.showinfo('FileFlow', 'An operation is running. Close after it finishes.')
        else:
            self.destroy()


if __name__ == '__main__':
    App().mainloop()
