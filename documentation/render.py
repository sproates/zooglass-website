"""Compose numbered preview pages around immutable content and original API files."""
from html import escape
from importlib.metadata import version as package_version
import json
from pathlib import Path
from urllib.parse import quote

from site_layout import SiteLayout
from .bundles import digest, load
from .guides import render as render_guide, topic_url
from .javadoc import transform, TRANSFORM

ROOT = Path(__file__).resolve().parent


def edition_url(edition):
    return f'/documentation/{edition.version}/'


def unavailable_url(edition, profile, topic):
    return edition_url(edition) + f'unavailable/{profile}/{topic}/'


def versions(editions, selected, profile=None, topic=None, api=None):
    links = []
    for edition in editions:
        target = edition_url(edition)
        if api is not None:
            target = (edition_url(edition) + 'embedded/api/' + quote(api) if api in edition.api
                      else unavailable_url(edition, 'embedded', 'api'))
        elif profile and topic:
            found = next((t for t in edition.topics if (t['profile'], t['id']) == (profile, topic)), None)
            target = topic_url(edition, found) if found else unavailable_url(edition, profile, topic)
        current = ' aria-current="page"' if edition.version == selected.version else ''
        links.append(f'<a href="{target}"{current}>{edition.version}</a>')
    return '<nav aria-label="Documentation versions">' + ''.join(links) + '</nav>'


def header(editions, edition, profile=None, topic=None, api=None):
    label = 'Unpublished candidate' if edition.release['status'] == 'candidate' else 'Historical embedded release'
    return ('<aside class="zg-edition" aria-label="Documentation edition">'
            '<a href="/documentation/">Documentation</a>'
            f'<strong>ZooGlass {edition.version} · {escape(profile or "Overview")}</strong>'
            f'<span>{label} · Incomplete documentation preview</span>'
            + versions(editions, edition, profile, topic, api)
            + f'<a href="{edition_url(edition)}">Edition overview</a>'
            + ''.join(f'<a href="{edition_url(edition)}{p}/">{"Service guide" if p == "service" else "Embedded guide"}</a>' for p in edition.release['profiles'])
            + '</aside>')


def renderer_sources():
    files = list(ROOT.glob('*.py')) + [ROOT / 'style.css', ROOT / 'search.js']
    files += [ROOT.parent / name for name in ('build.py', 'site_layout.py', 'requirements-docs.txt')]
    files += [ROOT.parent / 'src' / name for name in
              ('layout.html', 'header.html', 'footer.html', 'folio.css', 'site-header.css')]
    return {path.relative_to(ROOT.parent).as_posix(): digest(path.read_bytes()) for path in files}


def build(output, base, config):
    editions, catalogue_hash = load(config)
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
                                'documentation', documentation=True, preview=True, body_class='folio zg-docs',
                                extra_head=f'<link rel="stylesheet" href="{css}">'))

    cards = ''.join(f'<li><h2><a href="{edition_url(e)}">ZooGlass {e.version}</a></h2>'
                    f'<p>{"Service and embedded · unpublished candidate" if e.release["status"] == "candidate" else "Embedded only · published product"}</p>'
                    '<p>Incomplete documentation preview</p></li>' for e in reversed(editions))
    guide_page('Documentation', '<main id="content" class="doc-overview"><p class="eyebrow">Guides &amp; API reference</p>'
               '<h1>Documentation</h1><p>Choose a version, then the service or embedded Java guide.</p>'
               '<p class="doc-note">Preview: these guides are being assembled and audited. No latest-complete edition is available yet.</p>'
               f'<ul class="edition-cards">{cards}</ul><p>Embedded 0.1.0–0.1.2 documentation is not yet prepared.</p></main>', '/documentation/')
    all_topics = {(t['profile'], t['id']) for e in editions for t in e.topics} | {('embedded', 'api')}
    for edition in editions:
        root = edition_url(edition)
        sections = ''.join(f'<li><a href="{root}{p}/">{ "Standalone service" if p == "service" else "Embedded Java"}</a></li>' for p in edition.release['profiles'])
        historical = ('<p>No standalone service was released under this version. Select the explicitly labelled combined candidate above to preview its service guide.</p>'
                      if edition.release['profiles'] == ['embedded'] else '<p>This candidate is unpublished; no service download is offered.</p>')
        guide_page('ZooGlass ' + edition.version, header(editions, edition) + '<main id="content" class="doc-overview">'
                   f'<h1>ZooGlass {edition.version}</h1>{historical}<ul>{sections}</ul>'
                   f'<p>Guide revision {edition.manifest["plan"]["documentationRevision"]}. '
                   f'<a href="https://github.com/sproates/zooglass/tree/{edition.release["sourceCommit"]}">Product source</a>.</p>'
                   f'<p><a href="{root}search/">Browse this edition’s topics</a></p></main>', root)
        searches[edition.version] = []
        for profile in edition.release['profiles']:
            topics = [t for t in edition.topics if t['profile'] == profile]
            nav = '<nav class="doc-sidebar" aria-label="Guide chapters"><h2>' + ('Standalone service' if profile == 'service' else 'Embedded Java') + '</h2><ul>' + ''.join(
                f'<li><a href="{topic_url(edition,t)}">{escape(t["title"])}</a></li>' for t in topics) + '</ul>'
            if profile == 'embedded':
                nav += f'<a href="{root}embedded/api/index.html">Javadoc API reference</a>'
            nav += '</nav>'
            guide_page(profile.title(), header(editions, edition, profile) + '<main id="content" class="doc-overview">'
                       f'<h1>{"Standalone service" if profile == "service" else "Embedded Java"}</h1>{nav}</main>', root + profile + '/')
            for index, topic in enumerate(topics):
                html, toc = render_guide(edition, topic)
                caveat = ('<p class="doc-note">This shared configuration reference includes service-only settings. '
                          'Embedded applicability and complete mode guidance are still being audited.</p>' if topic['id'] == 'configuration' else '')
                if topic['profile'] == 'embedded' and topic['id'] == 'getting-started':
                    caveat += '<p class="doc-note">Seed guide: the retained setup recipe below still targets embedded 0.1.0. It has not yet been updated or verified as a setup guide for this edition. Use the Javadoc reference for this edition’s API.</p>'
                previous = f'<a rel="prev" href="{topic_url(edition,topics[index-1])}">← {escape(topics[index-1]["title"])}</a>' if index else ''
                following = f'<a rel="next" href="{topic_url(edition,topics[index+1])}">{escape(topics[index+1]["title"])} →</a>' if index + 1 < len(topics) else ''
                body = header(editions, edition, profile, topic['id']) + f'<div class="doc-columns">{nav}<main id="content" class="doc-article">'
                body += f'<nav aria-label="Breadcrumb"><a href="{root}">{edition.version}</a> / <a href="{root}{profile}/">{profile}</a></nav>'
                body += caveat + html + f'<nav class="doc-paging" aria-label="Previous and next chapters">{previous}{following}</nav></main>{toc}</div>'
                route = topic_url(edition, topic)
                guide_page(topic['title'], body, route)
                searches[edition.version].append((topic['title'], profile, route, edition.files['content/' + topic['source']].decode('utf-8').lower()))
        for profile, topic in sorted(all_topics):
            if topic != 'api' and any(t['profile'] == profile and t['id'] == topic for t in edition.topics):
                continue
            guide_page('Topic unavailable', header(editions, edition) + '<main id="content" class="doc-overview"><h1>Topic unavailable in this edition</h1>'
                       f'<p>The {escape(profile)} topic “{escape(topic)}” is not included in ZooGlass {edition.version}.</p>'
                       f'<p><a href="{root}">Browse this edition</a></p></main>', unavailable_url(edition, profile, topic))
        for name, raw in edition.api.items():
            route = root + 'embedded/api/' + name
            if name.endswith('.html'):
                raw = transform(raw, '<div class="api-site-shell">' + shell.header('documentation', True) + '</div>' + header(editions, edition, 'embedded', api=name),
                                css, base.rstrip('/') + route, shell.common['header_css'])
            write(route, raw)
        write(root + 'original-javadoc.jar', edition.files['api/javadoc.jar'])
        search_list = ''.join(f'<li data-search="{escape(text, quote=True)}"><a href="{url}">{escape(title)}</a> — {profile} · {edition.version}</li>' for title, profile, url, text in searches[edition.version])
        guide_page('Browse topics', header(editions, edition) + '<main id="content" class="doc-overview"><h1>Browse this edition</h1>'
                   f'<label for="guide-search">Search guides in {edition.version}</label><input id="guide-search" type="search" autocomplete="off">'
                   f'<p id="search-count" role="status">All topics in this edition. Filtering requires JavaScript.</p><ul>{search_list}</ul><script src="{search_script}" defer></script><p><a href="{root}embedded/api/search.html">Search the Javadoc API</a></p></main>', root + 'search/')
    manifest = {'format': 1, 'preview': True, 'catalogueSha256': catalogue_hash,
                'renderer': {'markdown-it-py': package_version('markdown-it-py'), 'mdurl': package_version('mdurl'), 'javadocTransform': TRANSFORM},
                'rendererSources': renderer_sources(),
                'editions': {e.version: {'bundleSha256': e.pin, 'originalJavadocSha256': digest(e.files['api/javadoc.jar'])} for e in editions},
                'renderedFiles': rendered}
    (output / 'documentation-deployment.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    return manifest
