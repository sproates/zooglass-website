"""Validate rendered preview inventory and every local HTML link/fragment offline."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit
import posixpath

from .bundles import digest


class Links(HTMLParser):
    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.ids, self.links = set(), []
        self.feed(raw.decode('utf-8'))

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if 'id' in attributes:
            self.ids.add(attributes['id'])
        for key in ('href', 'src'):
            if key in attributes:
                self.links.append(attributes[key])


def validate(output):
    output = Path(output).resolve()
    manifest = json.loads((output / 'documentation-deployment.json').read_text())
    expected = manifest['renderedFiles']
    actual = {p.relative_to(output).as_posix() for p in (output / 'documentation').rglob('*') if p.is_file()}
    expected_docs = {p for p in expected if p.startswith('documentation/')}
    if actual != expected_docs:
        raise ValueError('Rendered documentation inventory differs')
    for name, pin in expected.items():
        if digest((output / name).read_bytes()) != pin:
            raise ValueError('Rendered file differs: ' + name)
    pages = {p.relative_to(output).as_posix(): Links(p.read_bytes()) for p in output.rglob('*.html')}
    errors = []
    for name, parsed in pages.items():
        for url in parsed.links:
            link = urlsplit(url)
            if link.scheme or link.netloc:
                continue
            relative = unquote(link.path)
            target = posixpath.normpath(relative.lstrip('/') if relative.startswith('/') else posixpath.join(posixpath.dirname(name), relative)) if relative else name
            file = output / target
            if file.is_dir():
                target = target.rstrip('/') + '/index.html'
                file = output / target
            if not file.resolve().is_relative_to(output) or not file.is_file():
                errors.append(f'{name}: missing {url}')
            elif link.fragment and target in pages and unquote(link.fragment) not in pages[target].ids:
                errors.append(f'{name}: missing anchor {url}')
    if errors:
        raise ValueError('\n'.join(errors))
    return len(pages)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(f'Checked {validate(args.output)} HTML pages and local references')
