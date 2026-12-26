"""Compose numbered preview pages around immutable content and original API files."""
from html import escape
from importlib.metadata import version as package_version
import json
from pathlib import Path

from site_layout import SiteLayout
from .bundles import digest, load
from .guides import render as render_guide, topic_url
from .javadoc import transform, TRANSFORM
from .presentation import browser_downloads, edition_url, unavailable_url, toolbar, introduction, chapter_cards, edition_cards, api_setup_note, downloads

ROOT = Path(__file__).resolve().parent


def renderer_sources():
    files = list(ROOT.glob('*.py')) + [ROOT / 'style.css', ROOT / 'search.js']
    files += [ROOT.parent / name for name in ('build.py', 'site_layout.py', 'requirements-docs.txt')]
    files += [ROOT.parent / 'src' / name for name in
              ('layout.html', 'header.html', 'footer.html', 'folio.css', 'site-header.css')]
    return {path.relative_to(ROOT.parent).as_posix(): digest(path.read_bytes()) for path in files}


def build(output, base, config, *, activation=None, activation_sha256=None, handoff=None, stage=None):
    editions, catalogue_hash = load(config)
    supplied = (activation, activation_sha256, handoff, stage)
    if any(item is not None for item in supplied) and not all(item is not None for item in supplied):
        raise ValueError('Activation requires a record, independent pin, original handoff and stage')
    overlay = None
    if activation is not None:
        from .activation import load_activation
        overlay = load_activation(activation, activation_sha256, handoff, editions, stage)
    def navigation(edition, profile=None, topic=None, api=None):
        return toolbar(editions, edition, profile, topic, api, activated=overlay is not None,
                       latest=overlay.latest if overlay else None)
    output = Path(output)
    shell = SiteLayout(output, base)
    css_raw = (ROOT / 'style.css').read_bytes()
    css = '/assets/documentation.' + digest(css_raw)[:16] + '.css'
    (output / css.lstrip('/')).write_bytes(css_raw)
    search_raw = (ROOT / 'search.js').read_bytes()
    search_script = '/assets/documentation-search.' + digest(search_raw)[:16] + '.js'
    (output / search_script.lstrip('/')).write_bytes(search_raw)
    rendered, searches = {css.lstrip('/'): digest(css_raw), search_script.lstrip('/'): digest(search_raw)}, {}

    for key in ('css', 'header_css', 'favicon', 'touch_icon'):
        name = shell.common[key].lstrip('/')
        rendered[name] = digest((output / name).read_bytes())

    def write(route, raw):
        if not route.startswith('/') or route.startswith('//'):
            raise ValueError('Expected one rooted site route')
        from .bundles import path_name
        path = path_name(route[1:].rstrip('/')) + ('/index.html' if route.endswith('/') else '')
        if not (output / path).resolve().is_relative_to(output.resolve()):
            raise ValueError('Output route escapes preview directory')
        if path in rendered:
            raise ValueError('Duplicate output route: ' + route)
        destination = output / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw if isinstance(raw, bytes) else raw.encode())
        rendered[path] = digest(destination.read_bytes())

    def guide_page(title, body, route):
        write(route, shell.page(title + ' · ZooGlass documentation',
                                'Version-specific ZooGlass guides and API reference.', body, route,
                                'documentation', documentation=True, preview=overlay is None, body_class='folio zg-docs',
                                extra_head=f'<link rel="stylesheet" href="{css}">'))

    selected = (next(e for e in editions if e.version == overlay.latest) if overlay and overlay.latest else
                max(editions, key=lambda e: tuple(map(int, e.version.split('.')))))
    guide_page('Documentation', navigation(selected) + '<main id="content" class="doc-overview">'
               + introduction(selected) + edition_cards(selected)
               + f'<p class="doc-help"><a href="{edition_url(selected)}search/">Search the documentation →</a></p></main>', '/documentation/')
    all_topics = {(t['profile'], t['id']) for e in editions for t in e.topics} | {('embedded', 'api'), ('service', 'overview')}
    for edition in editions:
        root = edition_url(edition)
        guide_page('ZooGlass ' + edition.version, navigation(edition) + '<main id="content" class="doc-overview">'
                   + introduction(edition) + edition_cards(edition)
                   + (downloads(edition) if overlay else '')
                   + f'<p class="doc-help"><a href="{root}search/">Search the documentation →</a></p></main>', root)
        searches[edition.version] = []
        for profile in edition.release['profiles']:
            topics = [t for t in edition.topics if t['profile'] == profile]
            links = '<ul>' + ''.join(
                f'<li><a href="{topic_url(edition,t)}">{escape(t["title"])}</a></li>' for t in topics) + '</ul>'
            contents = ('<details class="doc-chapters"><summary>In this guide</summary>' + links + '</details>'
                        if len(topics) > 8 else '<h2>In this guide</h2>' + links)
            nav = '<nav class="doc-sidebar" aria-label="Guide chapters">' + contents + '</nav>'
            guide_page(profile.title(), navigation(edition, profile) + '<main id="content" class="doc-overview">'
                       + introduction(edition, profile) + chapter_cards(edition, profile) + '</main>', root + profile + '/')
            for index, topic in enumerate(topics):
                html, toc = render_guide(edition, topic)
                if profile == 'service' and topic['id'] == 'browser-client':
                    intro, heading, sections = html.partition('<h2 ')
                    html = intro + browser_downloads(edition, overlay is not None) + heading + sections
                caveat = ('<p class="doc-note">Some settings below apply only to the standalone service. '
                          'The embedded configuration guide is still being completed.</p>'
                          if topic['profile'] == 'embedded' and topic['id'] == 'configuration'
                          and not any(t['id'] == 'configuration-profiles' for t in topics) else '')
                if topic['source'] == 'zooglass/embedded/integration-guide.md':
                    caveat += '<p class="doc-note">This draft still shows the 0.1.0 setup example. It will be updated for this version before publication.</p>'
                previous = f'<a rel="prev" href="{topic_url(edition,topics[index-1])}">← {escape(topics[index-1]["title"])}</a>' if index else ''
                following = f'<a rel="next" href="{topic_url(edition,topics[index+1])}">{escape(topics[index+1]["title"])} →</a>' if index + 1 < len(topics) else ''
                body = navigation(edition, profile, topic['id']) + f'<div class="doc-columns">{nav}<main id="content" class="doc-article">'
                body += caveat + html + f'<nav class="doc-paging" aria-label="Previous and next chapters">{previous}{following}</nav></main>{toc}</div>'
                route = topic_url(edition, topic)
                guide_page(topic['title'], body, route)
                searches[edition.version].append((topic['title'], profile, route, edition.files['content/' + topic['source']].decode('utf-8').lower()))
        for profile, topic in sorted(all_topics - {('service', 'browser-client')}):
            if topic != 'api' and any(t['profile'] == profile and t['id'] == topic for t in edition.topics):
                continue
            guide_page('Topic unavailable', navigation(edition) + '<main id="content" class="doc-overview"><h1>Topic unavailable in this edition</h1>'
                       f'<p>The {escape(profile)} topic “{escape(topic)}” is not included in ZooGlass {edition.version}.</p>'
                       f'<p><a href="{root}">Browse this edition</a></p></main>', unavailable_url(edition, profile, topic))
        for name, raw in edition.api.items():
            route = root + 'embedded/api/' + name
            if name.endswith('.html'):
                raw = transform(raw, '<div class="api-site-shell">' + shell.header('documentation', True) + '</div>' + navigation(edition, 'embedded', api=name) + api_setup_note(edition),
                                css, base.rstrip('/') + route, shell.common['header_css'], preview=overlay is None)
            write(route, raw)
        write(root + 'original-javadoc.jar', edition.files['api/javadoc.jar'])
        search_list = ''.join(f'<li data-search="{escape(text, quote=True)}"><a href="{url}">{escape(title)}</a> — {profile} · {edition.version}</li>' for title, profile, url, text in searches[edition.version])
        guide_page('Browse topics', navigation(edition) + '<main id="content" class="doc-overview"><h1>Browse this edition</h1>'
                   f'<label for="guide-search">Search guides in {edition.version}</label><input id="guide-search" type="search" autocomplete="off">'
                   f'<p id="search-count" role="status">All topics in this edition. Filtering requires JavaScript.</p><ul>{search_list}</ul><script src="{search_script}" defer></script><p><a href="{root}embedded/api/search.html">Search the Javadoc API</a></p></main>', root + 'search/')
    if overlay and overlay.latest:
        target = '/documentation/' + overlay.latest + '/'
        write('/documentation/latest/', shell.page('Latest ZooGlass documentation',
              'The latest complete ZooGlass documentation.',
              f'<main id="content"><h1>Latest documentation</h1><p><a href="{target}">ZooGlass {overlay.latest}</a></p></main>',
              target, 'documentation', documentation=True,
              extra_head=f'<meta http-equiv="refresh" content="0;url={target}">'))
    manifest = {'format': 2 if overlay else 1, 'preview': overlay is None, 'catalogueSha256': catalogue_hash,
                'renderer': {'markdown-it-py': package_version('markdown-it-py'), 'mdurl': package_version('mdurl'), 'javadocTransform': TRANSFORM},
                'rendererSources': renderer_sources(),
                'editions': {e.version: {'bundleSha256': e.pin, 'originalJavadocSha256': digest(e.files['api/javadoc.jar'])} for e in editions},
                'renderedFiles': rendered}
    if overlay:
        manifest.update(activationSha256=overlay.pin, stage=overlay.stage, latestComplete=overlay.latest,
                        rendererCommit=overlay.renderer_commit)
    (output / 'documentation-deployment.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    return manifest
