"""CommonMark rendering and explicit source-path link resolution."""
from html import escape
import posixpath
import re
from urllib.parse import quote, unquote, urlsplit
from markdown_it import MarkdownIt


def topic_url(edition, topic):
    return f'/documentation/{edition.version}/{topic["profile"]}/{topic["id"]}/'


def slug(text):
    text = re.sub(r'[^\w\- ]', '', text.lower())
    return text.replace(' ', '-') or 'section'


def resolve_link(url, edition, topic):
    parsed = urlsplit(url)
    if parsed.scheme:
        if parsed.scheme not in ('https', 'http', 'mailto'):
            raise ValueError('Unsupported link scheme')
        if 'github.com/sproates/zooglass/' in url and '/main/' in url:
            raise ValueError('Moving source reference in pinned guide')
        return url, False
    if parsed.netloc or parsed.path.startswith('/'):
        raise ValueError('Unclassified absolute guide link: ' + url)
    if not parsed.path:
        return url, False
    source = posixpath.normpath(posixpath.join(posixpath.dirname(topic['source']), unquote(parsed.path)))
    matches = [t for t in edition.topics if t['source'] == source]
    selected = next((t for t in matches if t['profile'] == topic['profile']), matches[0] if matches else None)
    suffix = ('#' + parsed.fragment) if parsed.fragment else ''
    if selected:
        return topic_url(edition, selected) + suffix, False
    if source in edition.source_references:
        commit = edition.manifest['plan']['guideSourceCommit']
        return f'https://github.com/sproates/zooglass/blob/{commit}/{quote(source)}' + suffix, True
    raise ValueError('Unclassified guide reference: ' + source)


def render(edition, topic):
    parser = MarkdownIt('commonmark', {'html': False}).enable('table')
    tokens = parser.parse(edition.files['content/' + topic['source']].decode('utf-8'))
    counts, contents = {}, []
    for index, token in enumerate(tokens):
        if token.type == 'heading_open':
            text = tokens[index + 1].content
            base = slug(text)
            count = counts.get(base, 0)
            counts[base] = count + 1
            anchor = base + (f'-{count}' if count else '')
            token.attrSet('id', anchor)
            contents.append((token.tag, anchor, text))
        for child in token.children or []:
            if child.type == 'link_open':
                link, source = resolve_link(child.attrGet('href'), edition, topic)
                child.attrSet('href', link)
                if source:
                    child.attrSet('title', 'Source reference at this edition’s pinned commit')
                    child.attrSet('class', 'source-reference')
            elif child.type == 'image':
                raise ValueError('Guide images require an explicit asset rendering contract')
    toc = '<nav class="doc-toc" aria-label="On this page"><h2>On this page</h2><ul>' + ''.join(
        f'<li><a href="#{anchor}">{escape(title)}</a></li>' for level, anchor, title in contents if level == 'h2') + '</ul></nav>'
    return parser.renderer.render(tokens, parser.options, {}), toc
