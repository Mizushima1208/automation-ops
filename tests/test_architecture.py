import ast
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / 'src'


def dependencies(file):
    for node in ast.walk(ast.parse(file.read_text())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield node.module or ''


class OnionArchitecture(unittest.TestCase):
    def test_domains_only_use_pure_libraries(self):
        allowed = {'datetime', 're', 'urllib.parse'}
        for file in SRC.glob('*/domain.py'):
            with self.subTest(module=file.parent.name):
                self.assertLessEqual(set(dependencies(file)), allowed)

    def test_application_does_not_import_adapters(self):
        for file in SRC.glob('*/application.py'):
            for name in dependencies(file):
                with self.subTest(module=file.parent.name, dependency=name):
                    self.assertIn(name.rsplit('.', 1)[-1], {'config', 'domain', 'ports'})
