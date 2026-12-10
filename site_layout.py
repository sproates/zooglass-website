"""Shared website shell, navigation and fingerprinted presentation assets."""
from hashlib import sha256
from html import escape
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'src'

PAGES = {
    "index.html": "Overview",
    "behaviours.html": "Behaviours",
    "architecture.html": "Architecture",
    "demonstrations.html": "Demonstrations",
    "integrations.html": "Integrations",
    "integrations-kafka.html": "Connect Kafka",
    "integrations-rabbitmq.html": "Connect RabbitMQ",
    "integrations-recovery.html": "Kafka recovery",
    "integrations-embedded.html": "Embed ZooGlass in Java",
    "verification.html": "Verification",
    "verification-timeline.html": "Deterministic timeline simulator",
    "verification-evidence.html": "Runtime evidence",
    "demonstrations-orders.html": "Orders",
    "demonstrations-sports.html": "Sports",
}


def asset(source, output):
    pin = sha256(source.read_bytes()).hexdigest()[:16]
    relative = Path('assets') / f'{source.stem}.{pin}{source.suffix}'
    (output / 'assets').mkdir(parents=True, exist_ok=True)
    copyfile(source, output / relative)
    return relative.as_posix()


def render(template, values):
    for key, value in values.items():
        template = template.replace('{{' + key + '}}', value)
    return template


def navigation(current, documentation=False):
    links = []
    for target, label in PAGES.items():
        if target.startswith(('demonstrations-', 'verification-', 'integrations-')):
            continue
        selected = (target == current or any(target == category + '.html' and current.startswith(category + '-')
                                            for category in ('demonstrations', 'verification', 'integrations')))
        aria = ' aria-current="page"' if selected else ''
        href = '/' if target == 'index.html' else '/' + target
        links.append(f'<a href="{href}"{aria}>{label}</a>')
    if documentation:
        aria = ' aria-current="page"' if current == 'documentation' else ''
        links.append(f'<a href="/documentation/"{aria}>Documentation</a>')
    return '\n'.join(links)


class SiteLayout:
    def __init__(self, output, base):
        self.base = base
        self.common = {name: '/' + asset(SRC / filename, output) for name, filename in
                       (('css', 'folio.css'), ('header_css', 'site-header.css'),
                        ('favicon', 'favicon.svg'), ('touch_icon', 'apple-touch-icon.png'))}
        self.common['share_image'] = base.rstrip('/') + '/' + asset(SRC / 'share.png', output)
        self.common['footer'] = (SRC / 'footer.html').read_text()
        self.layout = (SRC / 'layout.html').read_text()
        self.header_template = (SRC / 'header.html').read_text()

    def header(self, current, documentation=False):
        return render(self.header_template, {'navigation': navigation(current, documentation)})

    def page(self, title, description, content, route, current, *, documentation=False,
             preview=False, body_class='folio', extra_head='', site_identity=''):
        return render(self.layout, dict(self.common, title=escape(title), description=escape(description),
                      page_content=content, body_class=body_class, extra_head=extra_head,
                      robots='<meta name="robots" content="noindex,nofollow">' if preview else '',
                      site_identity=site_identity, header=self.header(current, documentation),
                      canonical=escape(self.base.rstrip('/') + route)))
