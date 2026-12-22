"""Create a new, isolated demo folder; never modifies existing user files."""
from pathlib import Path
from tempfile import mkdtemp


def main():
    folder = Path(mkdtemp(prefix='fileflow-demo-'))
    samples = {
        'notes.txt': 'Example notes\n',
        'notes-copy.txt': 'Example notes\n',
        'budget.csv': 'item,cost\nNotebook,50\nPen,10\n',
        'hello.py': 'print("Hello, FileFlow!")\n',
        'readme.md': '# Example document\n',
        'unknown.data': 'Uncategorized sample\n',
        'diagram.svg': '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80"><circle cx="40" cy="40" r="30" fill="steelblue"/></svg>',
    }
    for name, content in samples.items():
        (folder / name).write_text(content, encoding='utf-8')
    print(f'Demo folder: {folder}')
    print('Choose this folder in FileFlow. It is safe to experiment with these sample files.')


if __name__ == '__main__':
    main()
