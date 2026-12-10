"""Insert a version header without reserialising generated Javadoc or scripts."""
from html.parser import HTMLParser

TRANSFORM = 'folio-api-v2'


class Structure(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=False)
        self.offsets = [0]
        for line in text.splitlines(keepends=True):
            self.offsets.append(self.offsets[-1] + len(line))
        self.head_end = None
        self.head = []
        self.body = []
        self.feed(text)

    def handle_endtag(self, tag):
        if tag == 'head':
            line, column = self.getpos()
            self.head_end = self.offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        line, column = self.getpos()
        offset = self.offsets[line - 1] + column + len(self.get_starttag_text())
        if tag == 'head':
            self.head.append(offset)
        if tag == 'body':
            self.body.append(offset)


def transform(raw, header, stylesheet, canonical, header_stylesheet=None):
    text = raw.decode('utf-8')
    structure = Structure(text)
    if len(structure.head) != 1 or len(structure.body) != 1 or structure.head_end is None:
        raise ValueError('Expected one Javadoc head and body')
    additions = [(structure.head_end, '<meta name="robots" content="noindex,nofollow">'
                  f'<link rel="stylesheet" href="{stylesheet}"><link rel="canonical" href="{canonical}">'
                  + (f'<link rel="stylesheet" href="{header_stylesheet}">' if header_stylesheet else '')),
                 (structure.body[0], header)]
    for offset, content in sorted(additions, reverse=True):
        text = text[:offset] + content + text[offset:]
    return text.encode('utf-8')
