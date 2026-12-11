"""Validate publication authority separately from immutable documentation contents."""
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
import subprocess

from .bundles import decode, digest, fields, matches, require
from .import_handoff import encoded, read_handoff, regular

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL = {'0.1.0', '0.1.1', '0.1.2', '0.1.3'}
VERSION = r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)'


@dataclass(frozen=True)
class Activation:
    pin: str
    stage: str
    latest: str | None
    record: dict

    @property
    def renderer_commit(self):
        return self.record['website']['rendererCommit']


def verify_renderer(commit):
    """Allow later control-only commits, but require the exact pinned renderer files."""
    require(matches(commit, '[0-9a-f]{40}'), 'Invalid renderer commit')
    from .render import renderer_sources
    current = renderer_sources()
    def git(*args):
        environment = {key: value for key, value in os.environ.items()
                       if key not in {'ZOOGLASS_CENTRAL_TOKEN', 'ZOOGLASS_GITHUB_TOKEN'}}
        return subprocess.check_output(['git', '-C', str(ROOT), *args], timeout=30, env=environment)
    require(git('rev-parse', commit + '^{commit}').decode().strip() == commit, 'Unknown renderer commit')
    tracked = git('ls-tree', '-r', '--name-only', commit, '--', 'documentation').decode().splitlines()
    expected = {name for name in tracked if name.endswith('.py')}
    expected.update(name for name in current if not name.startswith('documentation/') or not name.endswith('.py'))
    require(expected == set(current), 'Renderer file inventory differs from pinned commit')
    require(all(digest(git('show', commit + ':' + name)) == pin for name, pin in current.items()),
            'Renderer bytes differ from pinned commit')


def check_publication(publication, version):
    fields(publication, ('repository', 'releaseId', 'tag', 'publishedAt', 'centralReportSha256',
                         'serviceReportSha256', 'releaseIndexSha256'), 'activation publication')
    require(publication['repository'] == 'sproates/zooglass' and publication['tag'] == 'v' + version
            and type(publication['releaseId']) is int and 0 < publication['releaseId'] < 2**63,
            'Invalid activation publication identity')
    require(matches(publication['publishedAt'], r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z'),
            'Invalid publication date')
    datetime.strptime(publication['publishedAt'], '%Y-%m-%dT%H:%M:%SZ')
    for key in ('centralReportSha256', 'serviceReportSha256', 'releaseIndexSha256'):
        require(matches(publication[key], '[0-9a-f]{64}'), 'Invalid public evidence hash')


def load_activation(path, pin, handoff, editions, stage):
    require(stage in ('numbered', 'latest'), 'Expected numbered or latest activation stage')
    require(matches(pin, '[0-9a-f]{64}'), 'Invalid activation SHA-256')
    raw = regular(Path(path))
    require(digest(raw) == pin, 'Activation differs from independent pin')
    value = decode(raw)
    fields(value, ('format', 'purpose', 'version', 'sourceCommit', 'packageSha256',
                   'assetsManifestSha256', 'admissionRequestSha256', 'publication',
                   'documentation', 'website', 'previous', 'previousActivationSha256',
                   'retainedPublications'), 'activation')
    require(type(value['format']) is int and value['format'] == 1
            and value['purpose'] == 'documentation-release-activation', 'Invalid activation purpose')
    version = value['version']
    require(matches(version, VERSION) and tuple(map(int, version.split('.'))) >= (0, 1, 4),
            'Activation requires a combined release')
    require(matches(value['sourceCommit'], '[0-9a-f]{40}'), 'Invalid activation source commit')
    for key in ('packageSha256', 'assetsManifestSha256', 'admissionRequestSha256'):
        require(matches(value[key], '[0-9a-f]{64}'), 'Invalid activation identity hash')
    check_publication(value['publication'], version)
    website = value['website']
    fields(website, ('repository', 'rendererCommit'), 'activation website')
    require(website['repository'] == 'sproates/zooglass-website', 'Unexpected website repository')
    verify_renderer(website['rendererCommit'])

    documentation = value['documentation']
    fields(documentation, ('handoffSha256', 'reviewSha256', 'editions'), 'activation documentation')
    for key in ('handoffSha256', 'reviewSha256'):
        require(matches(documentation[key], '[0-9a-f]{64}'), 'Invalid documentation authority hash')
    handoff = Path(handoff)
    retained = read_handoff(handoff, documentation['handoffSha256'])
    original_raw = regular(handoff / 'handoff.json')
    require(digest(original_raw) == documentation['handoffSha256'], 'Handoff changed during activation')
    original = decode(original_raw)
    require(encoded(documentation['editions']) == encoded(original['editions']), 'Activation handoff editions differ')
    by_version = {edition.version: edition for edition in editions}
    require(set(by_version) == {entry['version'] for entry in retained['editions']}
            and version in by_version, 'Activation edition inventory differs')
    publications = value['retainedPublications']
    fields(publications, set(by_version) - HISTORICAL - {version}, 'retained publications')
    previous_pin = value['previousActivationSha256']
    require((not publications and previous_pin is None)
            or (bool(publications) and matches(previous_pin, '[0-9a-f]{64}')),
            'Previous activation pin differs from retained publication inventory')
    release_ids = {value['publication']['releaseId']}
    for entry in original['editions']:
        edition = by_version[entry['version']]
        plan = edition.manifest['plan']
        require(entry['sha256'] == edition.pin and entry['sourceCommit'] == edition.release['sourceCommit']
                and entry['guideSourceCommit'] == plan['guideSourceCommit']
                and entry['documentationRevision'] == plan['documentationRevision']
                and entry['javadocSha256'] == digest(edition.files['api/javadoc.jar'])
                and len(entry['sourceReferences']) <= 200
                and len(entry['sourceReferences']) == len(edition.source_references)
                and set(entry['sourceReferences']) == edition.source_references,
                'Activated edition differs from loaded contents')
        if edition.version == version:
            require(edition.release['sourceCommit'] == value['sourceCommit']
                    and edition.release['status'] == 'candidate'
                    and edition.release['profiles'] == ['service', 'embedded'],
                    'Activation product identity differs')
        elif edition.version in HISTORICAL:
            require(edition.release['status'] == 'published' and edition.release['profiles'] == ['embedded'],
                    'Historical activation must retain published embedded identity')
        else:
            require((0, 1, 4) <= tuple(map(int, edition.version.split('.')))
                    < tuple(map(int, version.split('.'))), 'Retained release must precede activation target')
            publication = publications[edition.version]
            fields(publication, ('activationSha256', 'sourceCommit', 'packageSha256', 'assetsManifestSha256',
                                 'publication', 'edition'), 'retained publication')
            for key in ('activationSha256', 'packageSha256', 'assetsManifestSha256'):
                require(matches(publication[key], '[0-9a-f]{64}'), 'Invalid retained publication hash')
            check_publication(publication['publication'], edition.version)
            require(publication['publication']['releaseId'] not in release_ids,
                    'Duplicate retained GitHub release ID')
            release_ids.add(publication['publication']['releaseId'])
            require(publication['sourceCommit'] == entry['sourceCommit']
                    and encoded(publication['edition']) == encoded(entry)
                    and edition.release['status'] == 'candidate'
                    and edition.release['profiles'] == ['service', 'embedded'],
                    'Retained publication differs from original combined edition')

    previous = value['previous']
    fields(previous, ('websiteLatest', 'githubLatest'), 'previous pointers')
    latest = previous['websiteLatest']
    require(latest is None or (isinstance(latest, str) and latest in by_version
            and tuple(map(int, latest.split('.'))) <= tuple(map(int, version.split('.')))),
            'Previous website latest is not a retained eligible edition')
    github = previous['githubLatest']
    fields(github, ('id', 'tag'), 'previous GitHub latest')
    require(type(github['id']) is int and 0 < github['id'] < 2**63
            and isinstance(github['tag'], str) and 1 <= len(github['tag']) <= 200
            and not any(ord(char) < 32 or ord(char) == 127 for char in github['tag']), 'Invalid previous GitHub identity')
    return Activation(pin, stage, version if stage == 'latest' else latest, value)
