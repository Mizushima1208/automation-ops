import importlib.util
from pathlib import Path
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'src/note/infrastructure/mac'
spec = importlib.util.spec_from_file_location('note_health_layout', SOURCE / 'note_health.py')
import sys
sys.path.insert(0, str(SOURCE))
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)


class NoteLayout(unittest.TestCase):
    def test_legacy_absolute_receipt_pointer_resolves_to_moved_output(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            canonical = base / 'data/note/output/note-publications'
            canonical.mkdir(parents=True)
            old = base / 'reports'
            old.mkdir()
            (old / 'note-publications').symlink_to(canonical, target_is_directory=True)
            receipt = 'scheduled.json'
            self.assertTrue(health.same_path(str(old / 'note-publications' / receipt), canonical / receipt))
            self.assertFalse(health.same_path(str(old / 'note-publications' / 'other.json'), canonical / receipt))
            self.assertFalse(health.same_path(receipt, canonical / receipt))
