"""Insert a version header without reserialising generated Javadoc or scripts."""
from html import escape
from html.parser import HTMLParser

TRANSFORM = 'folio-api-v3'


class Structure(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=False)
        self.offsets = [0]
        for line in text.splitlines(keepends=True):
            self.offsets.append(self.offsets[-1] + len(line))
        self.head_end = None
        self.head = []
        self.body = []
        self.api_buttons = []
        self.feed(text)

    def handle_endtag(self, tag):
        if tag == 'head':
            line, column = self.getpos()
            self.head_end = self.offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        line, column = self.getpos()
        offset = self.offsets[line - 1] + column + len(self.get_starttag_text())
        if tag == 'button' and dict(attrs).get('id') == 'navbar-toggle-button':
            self.api_buttons.append((offset - len(self.get_starttag_text()), offset, attrs))
        if tag == 'head':
            self.head.append(offset)
        if tag == 'body':
            self.body.append(offset)


def transform(raw, header, stylesheet, canonical, header_stylesheet=None, *, preview=True):
    text = raw.decode('utf-8')
    structure = Structure(text)
    if len(structure.head) != 1 or len(structure.body) != 1 or structure.head_end is None:
        raise ValueError('Expected one Javadoc head and body')
    additions = [(structure.head_end, ('<meta name="robots" content="noindex,nofollow">' if preview else '') +
                  f'<link rel="stylesheet" href="{stylesheet}"><link rel="canonical" href="{canonical}">'
                  + (f'<link rel="stylesheet" href="{header_stylesheet}">' if header_stylesheet else '')),
                 (structure.body[0], header)]
    edits = [(offset, offset, content) for offset, content in additions]
    if len(structure.api_buttons) > 1:
        raise ValueError('Expected at most one API navigation toggle')
    for start, end, attributes in structure.api_buttons:
        attributes = dict(attributes)
        attributes['aria-label'] = 'API tools'
        tag = '<button' + ''.join(f' {key}="{escape(value or "", quote=True)}"' for key, value in attributes.items()) + '>'
        edits.append((start, end, tag + '<span class="api-tools-label">API tools</span>'))
    for start, end, content in sorted(edits, reverse=True):
        text = text[:start] + content + text[end:]
    return text.encode('utf-8')
