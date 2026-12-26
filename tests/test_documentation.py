"""Publication-independent contracts using small, explicit content fixtures."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from documentation.bundles import digest, load, unpack
from documentation.guides import render as guide
from documentation.javadoc import transform
from documentation.render import build
from documentation.validate import validate


def zipped(files):
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
    return buffer.getvalue()


def fixture(folder, versions=('0.1.3', '0.1.4')):
    entries = []
    for version in versions:
        published = tuple(map(int, version.split('.'))) < (0, 1, 4)
        profiles = ['embedded'] if published else ['service', 'embedded']
        api = zipped({'index.html': b'<html><head></head><body><a href="Type.html#method()">API</a></body></html>',
                      'Type.html': b'<html><head><script src="search.js"></script></head><body><h1 id="method()">Method</h1></body></html>',
                      'search.html': b'<html><head></head><body>Search</body></html>', 'search.js': b'const unchanged = "<body>";'})
        topics = [{'id': 'intro', 'profile': p, 'title': 'Introduction', 'source': p + '/intro.md'} for p in profiles]
        if not published:
            # Full-site fixtures include the routes linked by the product entry points.
            topics += [{'id': 'getting-started', 'profile': p, 'title': 'Getting started',
                        'source': p + '/getting-started.md'} for p in profiles]
            topics.append({'id': 'controls', 'profile': 'embedded', 'title': 'Controls',
                           'source': 'embedded/controls.md'})
        browser = tuple(map(int, version.split('.'))) >= (0, 1, 5)
        if browser:
            topics.append({'id': 'browser-client', 'profile': 'service', 'title': 'Browser client',
                           'source': 'service/browser-client.md'})
        files = {'api/javadoc.jar': api} | {'content/' + t['source']: b'# Introduction\n\n## Start here\n\n[Jump](#start-here)\n\n| A | B |\n| - | - |\n| 1 | 2 |\n\n```java\nString x = "<x>";\n```' for t in topics}
        names = [f'zooglass-embedded-{version}{suffix}' for suffix in
                 ('.jar', '.pom', '-sources.jar', '-javadoc.jar')]
        if not published: names.append(f'zooglass-{version}.jar')
        if browser:
            names.extend([f'zooglass-browser-{version}.zip', f'zooglass-browser-{version}.tgz'])
        artifacts = {}
        for name in names:
            location = ({'url': f'https://repo.maven.apache.org/maven2/io/zooglass/zooglass-embedded/{version}/{name}'}
                        if published else {'path': ('first/payload/' if name.startswith('zooglass-embedded-')
                                                    else 'browser/downloads/' if name.startswith('zooglass-browser-')
                                                    else 'combined/') + name})
            artifacts[name] = location | {'sha256': digest(api) if name.endswith('-javadoc.jar') else 'b' * 64}
        evidence = ({name: {'url': f'https://github.com/sproates/zooglass/releases/download/embedded-v{version}/{name}',
                           'sha256': 'c' * 64} for name in ('candidate.json', 'public-consumer-report.json')}
                    if published else {name: {'path': path, 'sha256': 'c' * 64} for name, path in
                                       (('candidate.json', 'first/manifest.json'), ('combined.json', 'combined/manifest.json'))})
        release = {'version': version, 'sourceCommit': 'a' * 40, 'status': 'published' if published else 'candidate',
                   'profiles': profiles, 'tag': 'embedded-v' + version if published else None,
                   'publishedAt': '2026-12-09T19:01:59Z' if published else None,
                   'coordinates': {'groupId': 'io.zooglass', 'artifactId': 'zooglass-embedded', 'version': version},
                   'artifacts': artifacts, 'evidence': evidence}
        manifest = {'format': 1, 'release': release, 'javadocTransform': 'none',
                    'plan': {'format': 1, 'retrospective': False, 'version': version, 'status': 'preview', 'guideSourceCommit': 'a' * 40, 'documentationRevision': 1, 'topics': topics, 'assets': []},
                    'files': {n: digest(raw) for n, raw in files.items()}}
        raw = zipped(files | {'manifest.json': json.dumps(manifest).encode()})
        (folder / (version + '.zip')).write_bytes(raw)
        entries.append({'version': version, 'bundle': version + '.zip', 'sha256': digest(raw), 'sourceCommit': 'a' * 40,
                        'javadocSha256': digest(api), 'sourceReferences': []})
    config = folder / 'preview.json'
    config.write_text(json.dumps({'format': 1, 'latestComplete': None, 'editions': entries}))
    return config


class DocumentationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = fixture(self.root)

    def output(self, name):
        result = self.root / name
        (result / 'assets').mkdir(parents=True)
        (result / 'index.html').write_text('<html><body>Product</body></html>')
        from site_layout import PAGES
        for filename in PAGES:
            (result / filename).write_text('<html><body>Product page</body></html>')
        (result / 'favicon.ico').write_bytes(b'icon')
        return result

    def test_browser_preview_preserves_historical_navigation_and_withholds_downloads(self):
        output = self.output('out')
        config = fixture(self.root, ('0.1.3', '0.1.4', '0.1.5'))
        build(output, 'https://preview.example/', config)
        validate(output)
        docs = output / 'documentation'
        page = (docs / '0.1.5/service/browser-client/index.html').read_text()
        for expected in ('zooglass-browser-0.1.5.zip', 'zooglass-browser-0.1.5.tgz', 'b' * 64,
                         'href="/documentation/0.1.3/">0.1.3</a>', 'href="/documentation/0.1.4/service/">0.1.4</a>'):
            self.assertIn(expected, page)
        for absent in ('releases/download/', 'npm install @zooglass/browser@', '0.1.4 · upcoming'):
            self.assertNotIn(absent, page)
        self.assertFalse(list((docs / '0.1.4').rglob('browser-client')))

    def test_real_routes_headers_tables_code_and_local_references(self):
        output = self.output('out')
        build(output, 'https://preview.example/', self.config)
        self.assertGreater(validate(output), 15)
        html = (output / 'documentation/0.1.4/service/intro/index.html').read_text()
        for expected in ('id="start-here"', '<table>', '&lt;x&gt;', 'noindex,nofollow', 'Version 0.1.4 · upcoming', 'Draft preview'):
            self.assertIn(expected, html)
        self.assertFalse((output / 'documentation/latest').exists())

    def test_adding_edition_changes_navigation_not_historical_inputs_or_api(self):
        single = fixture(self.root, ('0.1.3',))
        before = build(self.output('before'), 'https://preview.example/', single)
        before_html = (self.root / 'before/documentation/0.1.3/embedded/intro/index.html').read_text()
        fixture(self.root)
        after = build(self.output('after'), 'https://preview.example/', self.config)
        self.assertEqual(before['editions']['0.1.3'], after['editions']['0.1.3'])
        after_html = (self.root / 'after/documentation/0.1.3/embedded/intro/index.html').read_text()
        self.assertNotIn('/documentation/0.1.4/', before_html)
        self.assertIn('/documentation/0.1.4/embedded/intro/', after_html)
        self.assertEqual(before_html.split('<main id="content"')[1].split('</main>')[0],
                         after_html.split('<main id="content"')[1].split('</main>')[0])
        for subpath in ('original-javadoc.jar', 'embedded/api/search.js'):
            self.assertEqual((self.root / 'before/documentation/0.1.3' / subpath).read_bytes(), (self.root / 'after/documentation/0.1.3' / subpath).read_bytes())

    def test_historical_api_setup_correction_preserves_original_archive(self):
        self.config = fixture(self.root, ('0.1.1', '0.1.2', '0.1.3'))
        output = self.output('history'); build(output, 'https://preview.example/', self.config)
        editions, _ = load(self.config)
        for edition in editions:
            page = (output / f'documentation/{edition.version}/embedded/api/index.html').read_text()
            if edition.version in ('0.1.1', '0.1.2'):
                self.assertIn('The original API reference shows an older dependency version.', page)
                self.assertIn(f'Use the {edition.version} setup instructions', page)
            else:
                self.assertNotIn('shows an older dependency version', page)
            original = output / f'documentation/{edition.version}/original-javadoc.jar'
            self.assertEqual(original.read_bytes(), edition.files['api/javadoc.jar'])

    def test_missing_topic_switch_is_an_explicit_static_notice(self):
        output = self.output('out'); build(output, 'https://preview.example/', self.config)
        source = (output / 'documentation/0.1.4/service/intro/index.html').read_text()
        self.assertIn('/documentation/0.1.3/unavailable/service/intro/', source)
        notice = (output / 'documentation/0.1.3/unavailable/service/intro/index.html').read_text()
        self.assertIn('Topic unavailable in this edition', notice)
        self.assertIn('Browse this edition', notice)

    def test_guides_and_api_reuse_site_navigation_without_api_css_leakage(self):
        from site_layout import SiteLayout
        output = self.output('out')
        build(output, 'https://preview.example/', self.config)
        shell = SiteLayout(output, 'https://preview.example/')
        guide_html = (output / 'documentation/0.1.3/embedded/intro/index.html').read_text()
        api_html = (output / 'documentation/0.1.3/embedded/api/Type.html').read_text()
        for html in (guide_html, api_html):
            self.assertIn(shell.header('documentation', True), html)
            self.assertIn(shell.common['header_css'], html)
            self.assertIn('aria-current="page">Documentation</a>', html)
            self.assertNotIn('Latest (', html)
        self.assertIn('class="folio zg-docs"', guide_html)
        self.assertIn(shell.common['css'], guide_html)
        self.assertIn('class="project-credit"', guide_html)
        self.assertNotIn(shell.common['css'], api_html)
        self.assertNotIn('{{', guide_html)

    def test_version_picker_scales_and_profile_landing_has_one_title(self):
        from dataclasses import replace
        from documentation.presentation import toolbar
        editions, _ = load(self.config)
        choices = [replace(editions[-1], version=f'1.0.{n}') for n in range(30)]
        html = toolbar(choices, choices[-1], 'embedded', 'intro')
        self.assertIn('<details class="version-picker">', html)
        self.assertEqual(html.count('<summary>'), 1)
        self.assertEqual(html.count('<li>'), 30)
        self.assertIn('/documentation/1.0.0/embedded/intro/', html)
        output = self.output('out'); build(output, 'https://preview.example/', self.config)
        profile = (output / 'documentation/0.1.4/embedded/index.html').read_text()
        self.assertEqual(profile.count('<h1>Embedded Java</h1>'), 1)
        self.assertNotIn('<h2>Embedded Java</h2>', profile)
        self.assertNotIn('Guide revision', profile)
        self.assertNotIn('Unpublished candidate', profile)
        self.assertIn('class="doc-card"', profile)

    def test_changed_bundle_wrong_product_or_api_pin_fail(self):
        original = json.loads(self.config.read_text())
        for key in ('sha256', 'sourceCommit', 'javadocSha256'):
            changed = deepcopy(original); changed['editions'][0][key] = 'b' * (40 if key == 'sourceCommit' else 64)
            self.config.write_text(json.dumps(changed))
            with self.assertRaises(ValueError): load(self.config)
        self.config.write_text(json.dumps(original))
        path = self.root / '0.1.3.zip'; path.write_bytes(path.read_bytes() + b'change')
        with self.assertRaisesRegex(ValueError, 'pin'): load(self.config)

    def test_unsafe_archive_paths_and_duplicates_fail(self):
        for name in ('../outside', '/absolute', 'a/../b', 'a//b', 'a\\b'):
            with self.subTest(name=name), self.assertRaises(ValueError): unpack(zipped({name: b'x'}))
        import warnings
        buffer = BytesIO()
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            with ZipFile(buffer, 'w') as archive:
                archive.writestr('same', 'one'); archive.writestr('same', 'two')
        with self.assertRaisesRegex(ValueError, 'Duplicate'): unpack(buffer.getvalue())

    def test_unlisted_guide_links_fail_and_classified_sources_are_pinned(self):
        editions, _ = load(self.config); edition = editions[0]; topic = edition.topics[0]
        edition.files['content/' + topic['source']] = b'# Intro\n\n[Elsewhere](other.md)'
        with self.assertRaisesRegex(ValueError, 'Unclassified'): guide(edition, topic)
        from dataclasses import replace
        html, _ = guide(replace(edition, source_references=frozenset({'embedded/other.md'})), topic)
        self.assertIn('/blob/' + 'a' * 40 + '/embedded/other.md', html)
        self.assertIn('source-reference', html)

    def test_javadoc_insertion_preserves_original_script_and_member_markup(self):
        raw = b'<!doctype html><html><head><link rel="stylesheet" href="generated.css"><script>const text="<body>";</script></head><body class="api"><h1 id="member()">Type</h1></body></html>'
        changed = transform(raw, '<aside>Version</aside>', '/assets/docs.css', 'https://preview.example/api/Type.html')
        self.assertIn(b'<script>const text="<body>";</script>', changed)
        self.assertGreater(changed.index(b'/assets/docs.css'), changed.index(b'generated.css'))
        self.assertIn(b'<body class="api"><aside>Version</aside><h1 id="member()">', changed)
        toggle = b'<button id="navbar-toggle-button" aria-controls="navbar-top" aria-expanded="false" aria-label="Toggle navigation"><span></span></button>'
        with_toggle = transform(raw.replace(b'</body>', toggle + b'</body>'), '', '', '')
        self.assertIn(b'aria-controls="navbar-top" aria-expanded="false" aria-label="API tools"', with_toggle)
        self.assertIn(b'<span class="api-tools-label">API tools</span><span></span>', with_toggle)
        with self.assertRaises(ValueError): transform(b'<html>No body</html>', '', '', '')

    def test_validation_rejects_changed_files_and_stale_topics(self):
        output = self.output('out'); build(output, 'https://preview.example/', self.config)
        extra = output / 'documentation/stale.html'; extra.write_text('obsolete')
        with self.assertRaisesRegex(ValueError, 'inventory'): validate(output)
        extra.unlink()
        page = output / 'documentation/0.1.3/index.html'; page.write_text(page.read_text() + 'changed')
        with self.assertRaisesRegex(ValueError, 'differs'): validate(output)


if __name__ == '__main__':
    unittest.main()
