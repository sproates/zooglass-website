"""Prepare isolated hosting fixtures and retain observed bytes; never deploy a site."""
import argparse
import http.client
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from documentation.bundles import decode, digest, require
from documentation.import_handoff import encoded, inventory
from deployment import freeze, git, read


def isolated_url(base):
    parsed = urlsplit(base)
    require(parsed.scheme == 'https' and parsed.netloc == 'sproates.github.io'
            and re.fullmatch(r'/[A-Za-z0-9_.-]+/', parsed.path)
            and parsed.path != '/zooglass-website/' and not parsed.query and not parsed.fragment,
            'Qualification requires an explicitly isolated Pages project URL')
    return parsed


def prepare(label, base, site, recovery):
    isolated_url(base)
    require(label in ('a', 'failed-b', 'b'), 'Unknown qualification fixture')
    if label == 'failed-b':
        raise ValueError('Deliberate pre-deployment qualification failure; existing site must remain unchanged')
    source = git('rev-parse', 'HEAD')
    site.mkdir(parents=True, exist_ok=False)
    (site / 'index.html').write_text('<!doctype html><title>Isolated Pages qualification</title><p>Fixture ' + label + '</p>\n')
    old = site / 'documentation/0.1.3/index.html'
    old.parent.mkdir(parents=True)
    old.write_text('<!doctype html><title>Retained edition fixture</title><p>Unchanged A content</p>\n')
    if label == 'b':
        new = site / 'documentation/0.1.4/index.html'
        new.parent.mkdir(parents=True)
        new.write_text('<!doctype html><title>New edition fixture</title><p>B content</p>\n')
    manifest = {'format': 1, 'baseUrl': base, 'rendererCommit': source, 'activationSha256': None,
                'stage': 'legacy', 'latestComplete': None, 'files': inventory(site)}
    (site / 'site-deployment.json').write_bytes(encoded(manifest))
    return freeze(site, recovery, source)


def observe(base, expected_site, output, *, request=None):
    parsed = isolated_url(base)
    expected = read(expected_site / 'site-deployment.json', 16 * 1024 * 1024)
    manifest = decode(expected)
    require(manifest['baseUrl'] == base, 'Fixture base differs')
    expected_files = manifest['files'] | {'site-deployment.json': digest(expected)}
    def get(name):
        connection = http.client.HTTPSConnection(parsed.netloc, timeout=30)
        try:
            connection.request('GET', parsed.path + name, headers={'Cache-Control': 'no-cache', 'User-Agent': 'ZooGlass-hosting-qualification'})
            response = connection.getresponse()
            require(response.status == 200, 'Could not observe isolated qualification page')
            raw = response.read(16 * 1024 * 1024 + 1)
            require(len(raw) <= 16 * 1024 * 1024, 'Qualification response exceeds bound')
            return raw
        finally:
            connection.close()
    request = request or get
    observed = {name: digest(request(name)) for name in expected_files}
    require(observed == expected_files, 'Isolated public fixture differs from retained artifact')
    result = {'format': 1, 'purpose': 'isolated-pages-observation', 'baseUrl': base,
              'observedPublicManifestSha256': digest(expected), 'files': observed}
    with output.open('xb') as destination:
        destination.write(encoded(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--label', choices=('a', 'failed-b', 'b'), required=True)
    prep.add_argument('--base-url', required=True)
    prep.add_argument('--site', type=Path, required=True)
    prep.add_argument('--recovery', type=Path, required=True)
    observed = commands.add_parser('observe')
    observed.add_argument('--base-url', required=True)
    observed.add_argument('--site', type=Path, required=True)
    observed.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    value = (prepare(args.label, args.base_url, args.site, args.recovery) if args.command == 'prepare'
             else observe(args.base_url, args.site, args.output))
    print(json.dumps(value, sort_keys=True))


if __name__ == '__main__':
    main()
