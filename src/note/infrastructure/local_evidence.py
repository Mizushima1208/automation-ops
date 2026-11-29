"""Translate existing Mac publication files without publishing or using a browser."""
import datetime as dt
import re


class LocalPublicationEvidence:
    def __init__(self, root, read_json, read_text):
        self.reports = root / 'reports'
        self.logs = root / 'logs'
        self.publications = self.reports / 'note-publications'
        self.read_json = read_json
        self.read_text = read_text

    def health(self, day):
        return self.read_json(self.reports / 'note-feedback/health' / f'{day}.json') or {}

    def receipts(self, day):
        return [
            self.read_json(self.publications / f'{day}-{theme}.json') or {}
            for theme in ('education', 'progress')
        ]

    def earlier_receipts(self, day):
        try:
            files = sorted(self.publications.glob('*.json'), reverse=True)[:120]
        except OSError:
            return []
        result = []
        for path in files:
            match = re.fullmatch(r'(\d{4}-\d{2}-\d{2})-(?:progress|education)\.json', path.name)
            if not match:
                continue
            try:
                earlier = dt.date.fromisoformat(match[1])
            except ValueError:
                continue
            if earlier < day:
                result.append((earlier, self.read_json(path) or {}))
        return result

    def has_prepared_article(self, day):
        return (self.publications / f'{day}-publish-attempt').exists() or any(
            (self.reports / 'note-articles' / f'{day}-{theme}' / 'article.json').is_file()
            for theme in ('education', 'progress')
        )

    def had_processing_error(self, day):
        log = self.read_text(self.logs / f'note-daily-{day}.log', tail=True) or ''
        return bool(re.search(r'note-daily end \(rc=[1-9]\d*\)', log))
