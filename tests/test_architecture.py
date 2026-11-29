import ast
import importlib.util
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / 'src'


def dependencies(file):
    package = '.'.join(('src', *file.parent.relative_to(SRC).parts))
    for node in ast.walk(ast.parse(file.read_text())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            rel = '.' * node.level + (node.module or '')
            if node.module:
                yield importlib.util.resolve_name(rel, package)
            else:
                for alias in node.names:
                    yield importlib.util.resolve_name(rel + alias.name, package)


class OnionArchitecture(unittest.TestCase):
    def test_domains_only_use_pure_libraries(self):
        allowed = {'datetime', 're', 'urllib.parse', 'unicodedata'}
        files = sorted({*SRC.glob('*/domain.py'), *SRC.glob('*/domain/*.py')})
        self.assertIn(SRC / 'monitoring/domain/status.py', files)
        for file in files:
            with self.subTest(module=file):
                self.assertLessEqual(set(dependencies(file)), allowed)

    def test_monitoring_application_does_not_import_outer_layers(self):
        allowed = {
            'datetime', 'typing',
            'src.monitoring.application.schedule_defaults',
            'src.monitoring.application.ports',
            'src.monitoring.domain.status',
            'src.fx_review.domain.diary',
        }
        files = sorted((SRC / 'monitoring/application').glob('*.py'))
        self.assertIn(SRC / 'monitoring/application/review.py', files)
        for file in files:
            with self.subTest(module=file):
                self.assertLessEqual(set(dependencies(file)), allowed)

    def test_note_application_does_not_import_web_or_filesystem_adapters(self):
        allowed = {
            'datetime', 'typing',
            'src.note.application.ports',
            'src.note.domain.publication',
        }
        files = sorted((SRC / 'note/application').glob('*.py'))
        self.assertIn(SRC / 'note/application/review_publication.py', files)
        for file in files:
            with self.subTest(module=file):
                self.assertLessEqual(set(dependencies(file)), allowed)

    def test_monitoring_runtime_does_not_import_presentation(self):
        for file in (SRC / 'monitoring/infrastructure').glob('*.py'):
            for name in dependencies(file):
                self.assertFalse(name.startswith('src.monitoring.interface'), name)
