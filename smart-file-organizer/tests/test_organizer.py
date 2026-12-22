import tempfile
import unittest
from pathlib import Path

from organizer import category, duplicates, execute, plan, undo


class OrganizerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root = self.base / 'files'
        self.root.mkdir()
        self.journal = self.base / 'history' / 'batch.json'

    def tearDown(self):
        self.temp.cleanup()

    def add(self, name, data=b'content'):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_categories(self):
        self.assertEqual(category(Path('photo.JPG')), 'Images')
        self.assertEqual(category(Path('budget.xlsx')), 'Spreadsheets')
        self.assertEqual(category(Path('unknown.xyz')), 'Other')

    def test_preview_read_only_and_nonrecursive(self):
        self.add('photo.jpg')
        self.add('.hidden.txt')
        self.add('desktop.ini')
        self.add('sub/note.txt')
        moves = plan(self.root)
        self.assertEqual(len(moves), 1)
        self.assertFalse((self.root / 'Images').exists())
        self.assertTrue((self.root / 'photo.jpg').exists())

    def test_move_and_undo(self):
        self.add('photo.jpg', b'photo')
        self.add('report.pdf', b'report')
        count, errors = execute(self.root, plan(self.root), self.journal)
        self.assertEqual((count, errors), (2, []))
        self.assertEqual((self.root / 'Images/photo.jpg').read_bytes(), b'photo')
        self.assertFalse((self.root / 'photo.jpg').exists())
        self.assertEqual(undo(self.journal), (2, []))
        self.assertEqual((self.root / 'photo.jpg').read_bytes(), b'photo')
        self.assertEqual(undo(self.journal), (0, []))

    def test_existing_destination(self):
        self.add('report.pdf', b'new')
        self.add('Documents/report.pdf', b'old')
        moves = plan(self.root)
        self.assertTrue(moves[0].destination.endswith('report (1).pdf'))
        self.assertEqual(execute(self.root, moves, self.journal), (1, []))
        self.assertEqual((self.root / 'Documents/report.pdf').read_bytes(), b'old')
        self.assertEqual((self.root / 'Documents/report (1).pdf').read_bytes(), b'new')

    def test_collision_after_preview(self):
        self.add('report.pdf', b'new')
        moves = plan(self.root)
        self.add('Documents/report.pdf', b'old')
        count, errors = execute(self.root, moves, self.journal)
        self.assertEqual(count, 0)
        self.assertTrue(errors)
        self.assertEqual((self.root / 'report.pdf').read_bytes(), b'new')
        self.assertEqual((self.root / 'Documents/report.pdf').read_bytes(), b'old')

    def test_changed_file(self):
        path = self.add('report.pdf')
        moves = plan(self.root)
        path.write_bytes(b'changed longer content')
        count, errors = execute(self.root, moves, self.journal)
        self.assertEqual(count, 0)
        self.assertTrue(errors)
        self.assertTrue(path.exists())

    def test_duplicate_hashing(self):
        self.add('a.txt', b'abc')
        self.add('b.pdf', b'abc')
        self.add('c.txt', b'xyz')
        groups, errors = duplicates(self.root)
        self.assertFalse(errors)
        self.assertEqual([[p.name for p in g] for g in groups], [['a.txt', 'b.pdf']])
        self.assertEqual(len(list(self.root.iterdir())), 3)

    def test_undo_never_overwrites(self):
        self.add('report.pdf', b'original')
        self.assertEqual(execute(self.root, plan(self.root), self.journal), (1, []))
        self.add('report.pdf', b'new')
        count, errors = undo(self.journal)
        self.assertEqual(count, 0)
        self.assertTrue(errors)
        self.assertEqual((self.root / 'report.pdf').read_bytes(), b'new')
        self.assertEqual((self.root / 'Documents/report.pdf').read_bytes(), b'original')

    def test_undo_preserves_edited_file(self):
        self.add('report.pdf', b'original')
        self.assertEqual(execute(self.root, plan(self.root), self.journal), (1, []))
        dest = self.root / 'Documents/report.pdf'
        dest.write_bytes(b'edited content')
        count, errors = undo(self.journal)
        self.assertEqual(count, 0)
        self.assertTrue(errors)
        self.assertEqual(dest.read_bytes(), b'edited content')

    def test_symlink_destination(self):
        self.add('report.pdf')
        outside = self.base / 'outside'
        outside.mkdir()
        try:
            (self.root / 'Documents').symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest('Symlinks unavailable')
        with self.assertRaises(OSError):
            plan(self.root)
        self.assertFalse(list(outside.iterdir()))


if __name__ == '__main__':
    unittest.main()
