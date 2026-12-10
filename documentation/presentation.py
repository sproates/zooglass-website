"""Reader navigation and introductions, separate from release provenance."""
from html import escape
from urllib.parse import quote

from .guides import topic_url


def edition_url(edition):
    return f'/documentation/{edition.version}/'


def unavailable_url(edition, profile, topic):
    return edition_url(edition) + f'unavailable/{profile}/{topic}/'


def version_picker(editions, selected, profile=None, topic=None, api=None, *, activated=False, latest=None):
    choices = []
    if activated and latest is not None:
        choices.append(f'<li><a href="/documentation/latest/">Latest ({latest})</a></li>')
    for edition in reversed(editions):
        target = edition_url(edition)
        if api is not None:
            target = (edition_url(edition) + 'embedded/api/' + quote(api) if api in edition.api
                      else unavailable_url(edition, 'embedded', 'api'))
        elif profile and topic:
            found = next((t for t in edition.topics if (t['profile'], t['id']) == (profile, topic)), None)
            target = topic_url(edition, found) if found else unavailable_url(edition, profile, topic)
        elif profile:
            target = (edition_url(edition) + profile + '/' if profile in edition.release['profiles']
                      else unavailable_url(edition, profile, 'overview'))
        current = ' aria-current="page"' if edition.version == selected.version else ''
        state = ' · upcoming' if edition.release['status'] == 'candidate' and not activated else ''
        choices.append(f'<li><a href="{target}"{current}>{edition.version}{state}</a></li>')
    state = ' · upcoming' if selected.release['status'] == 'candidate' and not activated else ''
    return ('<details class="version-picker"><summary>Version ' + selected.version + state + '</summary>'
            '<nav aria-label="Documentation versions"><ul>' + ''.join(choices) + '</ul></nav></details>')


def toolbar(editions, edition, profile=None, topic=None, api=None, *, activated=False, latest=None):
    active = 'api' if api is not None else profile
    sections = [('service', 'Service', 'service/'), ('embedded', 'Embedded Java', 'embedded/'),
                ('api', 'API reference', 'embedded/api/index.html')]
    links = ['<a class="doc-home" href="/documentation/">← Documentation home</a>']
    for key, title, path in sections:
        if key == 'service' and 'service' not in edition.release['profiles']:
            continue
        current = ' aria-current="page"' if key == active else ''
        links.append(f'<a href="{edition_url(edition) + path}"{current}>{title}</a>')
    return ('<div class="doc-toolbar"><nav class="doc-sections" aria-label="Documentation sections">'
            + ''.join(links) + '</nav><div class="doc-tools">'
            + ('' if activated else '<span class="draft-label">Draft preview</span>')
            + version_picker(editions, edition, profile, topic, api, activated=activated, latest=latest) + '</div></div>')


def downloads(edition):
    """Only the activated renderer calls this; every destination names a version."""
    version = edition.version
    links = []
    if 'service' in edition.release['profiles']:
        base = f'https://github.com/sproates/zooglass/releases/download/v{version}/'
        links.extend(((base + f'zooglass-{version}-service.zip', 'Download service ZIP'),
                      (base + f'zooglass-{version}.jar', 'Download executable JAR')))
    base = f'https://repo.maven.apache.org/maven2/io/zooglass/zooglass-embedded/{version}/'
    links.append((base + f'zooglass-embedded-{version}.jar', 'Download embedded JAR'))
    return '<nav class="doc-help" aria-label="Release downloads">' + ' · '.join(
        f'<a href="{url}">{label}</a>' for url, label in links) + '</nav>'


def card(title, description, url):
    return (f'<a class="doc-card" href="{url}"><h2><span class="doc-card-title">{escape(title)}</span><span aria-hidden="true">→</span></h2>'
            f'<p>{escape(description)}</p></a>')


def introduction(edition, profile=None):
    root = edition_url(edition)
    if profile == 'service':
        title, description = 'Standalone service', 'Run ZooGlass as a service and connect applications to its live views.'
    elif profile == 'embedded':
        title, description = 'Embedded Java', 'Maintain live views inside your Java application using the ZooGlass library.'
    else:
        title = 'Documentation'
        description = ('Run ZooGlass as a service, or use it inside a Java application.'
                       if 'service' in edition.release['profiles'] else 'Use ZooGlass inside your Java application.')
    return f'<h1>{title}</h1><p class="doc-lead">{description}</p>'



def chapter_cards(edition, profile):
    descriptions = {
        'getting-started': 'Add ZooGlass, configure a view and follow an example from input to result.',
        'configuration': 'Understand the settings that control sources, views and runtime behaviour.',
    }
    titles = {'getting-started': 'Getting started', 'configuration': 'Configuration'}
    cards = [card(titles.get(t['id'], t['title']), descriptions.get(t['id'], 'Read this chapter.'), topic_url(edition, t))
             for t in edition.topics if t['profile'] == profile]
    if profile == 'embedded':
        cards.append(card('API reference', 'Browse Java types, methods and usage details.',
                          edition_url(edition) + 'embedded/api/index.html'))
    return '<div class="doc-cards">' + ''.join(cards) + '</div>'


def edition_cards(edition):
    root = edition_url(edition)
    cards = []
    if 'service' in edition.release['profiles']:
        cards.append(card('Standalone service', 'Install, configure and operate ZooGlass as a separate service.', root + 'service/'))
    cards.append(card('Embedded Java', 'Add ZooGlass to your application and manage views through its Java API.', root + 'embedded/'))
    cards.append(card('API reference', 'Find Java types, methods and their contracts.', root + 'embedded/api/index.html'))
    return '<div class="doc-cards">' + ''.join(cards) + '</div>'


def api_setup_note(edition):
    # These immutable releases contain a previous release's dependency example.
    if edition.version not in ('0.1.1', '0.1.2'):
        return ''
    setup = next((topic for topic in edition.topics
                  if topic['profile'] == 'embedded' and topic['id'] == 'getting-started'), None)
    url = topic_url(edition, setup) if setup else edition_url(edition) + 'embedded/'
    return ('<aside class="doc-note api-setup-note">The original API reference shows an older dependency version. '
            f'<a href="{url}">Use the {edition.version} setup instructions</a>.</aside>')
