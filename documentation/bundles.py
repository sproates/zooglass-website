"""Read explicitly pinned preview bundles; never download during rendering."""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import stat
from zipfile import ZipFile

LIMIT = 64 * 1024 * 1024


def digest(raw):
    return sha256(raw).hexdigest()


def decode(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON key')
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid JSON number')))


def path_name(name):
    if not isinstance(name, str):
        raise ValueError('Expected a string archive path')
    path = PurePosixPath(name)
    if (not re.fullmatch(r'[A-Za-z0-9_.$/@+\-]+(?:\.[A-Za-z0-9_.$/@+\-]+)*', name)
            or path.is_absolute() or str(path) != name or '..' in path.parts):
        raise ValueError('Non-canonical archive path: ' + name)
    return name


def unpack(raw, *, directories=False):
    if len(raw) > LIMIT:
        raise ValueError('Archive exceeds size bound')
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 10000 or sum(e.file_size for e in entries) > LIMIT:
            raise ValueError('Expanded archive exceeds bound')
        seen, files = set(), {}
        for entry in entries:
            name = path_name(entry.filename.rstrip('/') if entry.is_dir() else entry.filename)
            if name in seen:
                raise ValueError('Duplicate archive path')
            seen.add(name)
            mode = (entry.external_attr >> 16) & 0o170000
            if entry.is_dir():
                if not directories:
                    raise ValueError('Unexpected directory entry')
                continue
            if mode not in (0, 0o100000):
                raise ValueError('Archive contains non-regular file')
            files[name] = archive.read(entry)
        return files


@dataclass(frozen=True)
class Edition:
    version: str
    pin: str
    manifest: dict
    files: dict
    api: dict
    source_references: frozenset

    @property
    def topics(self):
        return self.manifest['plan']['topics']

    @property
    def release(self):
        return self.manifest['release']


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(value, names, context):
    require(isinstance(value, dict) and set(value) == set(names), 'Invalid ' + context + ' fields')


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def content_path(value):
    require(matches(value, r'[A-Za-z0-9_.\-/]+')
            and not any(part in ('.', '..') for part in value.split('/')), 'Invalid content source path')
    return path_name(value)


def browser_files(version):
    if tuple(map(int, version.split('.'))) < (0, 1, 5):
        return ()
    return (f'zooglass-browser-{version}.zip', f'zooglass-browser-{version}.tgz')


def check_release(release):
    """Mirror the core format-1 product identity; documentation metadata is separate."""
    fields(release, ('version', 'status', 'profiles', 'tag', 'publishedAt', 'sourceCommit',
                     'coordinates', 'artifacts', 'evidence'), 'release identity')
    version = release['version']
    require(matches(version, r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)'), 'Invalid release version')
    require(matches(release['sourceCommit'], '[0-9a-f]{40}'), 'Invalid release source commit')
    require(release['coordinates'] == {'groupId': 'io.zooglass', 'artifactId': 'zooglass-embedded',
                                       'version': version}, 'Mismatched release coordinates')
    embedded = {f'zooglass-embedded-{version}{suffix}' for suffix in
                ('.jar', '.pom', '-sources.jar', '-javadoc.jar')}
    require(release['status'] in ('published', 'candidate'), 'Invalid release publication status')
    published = release['status'] == 'published'
    if published:
        require(version in ('0.1.0', '0.1.1', '0.1.2', '0.1.3') and release['profiles'] == ['embedded'],
                'Historical releases are embedded-only versions 0.1.0–0.1.3')
        require(release['tag'] == 'embedded-v' + version, 'Mismatched published tag')
        require(matches(release['publishedAt'], r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z'), 'Invalid publication date')
        datetime.strptime(release['publishedAt'], '%Y-%m-%dT%H:%M:%SZ')
        artifacts, evidence = embedded, {'candidate.json', 'public-consumer-report.json'}
    else:
        require(tuple(int(part) for part in version.split('.')) >= (0, 1, 4)
                and release['profiles'] == ['service', 'embedded'], 'Combined candidates require service and embedded profiles')
        require(release['tag'] is None and release['publishedAt'] is None, 'Candidate is not published')
        artifacts, evidence = embedded | {f'zooglass-{version}.jar', *browser_files(version)}, {'candidate.json', 'combined.json'}
    fields(release['artifacts'], artifacts, 'release artifact inventory')
    fields(release['evidence'], evidence, 'release evidence inventory')
    for group in ('artifacts', 'evidence'):
        for name, pin in release[group].items():
            fields(pin, ('url' if published else 'path', 'sha256'), 'release input pin')
            require(matches(pin['sha256'], '[0-9a-f]{64}'), 'Invalid release input SHA-256')
            if published:
                expected = (f'https://repo.maven.apache.org/maven2/io/zooglass/zooglass-embedded/{version}/{name}'
                            if group == 'artifacts' else
                            f'https://github.com/sproates/zooglass/releases/download/embedded-v{version}/{name}')
                require(pin['url'] == expected, 'Unexpected release input URL')
            else:
                expected = ({'candidate.json': 'first/manifest.json', 'combined.json': 'combined/manifest.json'}[name]
                            if group == 'evidence' else ('first/payload/' if name in embedded else 'browser/downloads/' if name in browser_files(version)
                                                        else 'combined/') + name)
                require(pin['path'] == expected, 'Unexpected candidate input path')


def check_plan(plan, release):
    """Match the core preview plan, including explicit retrospective provenance."""
    fields(plan, ('format', 'version', 'guideSourceCommit', 'documentationRevision',
                  'retrospective', 'status', 'topics', 'assets'), 'preview plan')
    require(type(plan['format']) is int and plan['format'] == 1
            and plan['version'] == release['version'] and plan['status'] == 'preview'
            and matches(plan['guideSourceCommit'], '[0-9a-f]{40}')
            and type(plan['documentationRevision']) is int and plan['documentationRevision'] >= 1
            and type(plan['retrospective']) is bool
            and (plan['guideSourceCommit'] == release['sourceCommit'] or plan['retrospective']),
            'Invalid preview guide provenance')
    require(isinstance(plan['topics'], list) and 1 <= len(plan['topics']) <= 200
            and isinstance(plan['assets'], list) and len(plan['assets']) <= 200, 'Invalid content inventory')
    identities, sources = set(), set()
    for topic in plan['topics']:
        fields(topic, ('id', 'profile', 'title', 'source'), 'topic')
        require(topic['profile'] in release['profiles'] and matches(topic['id'], '[a-z][a-z0-9-]*')
                and isinstance(topic['title'], str) and 1 <= len(topic['title']) <= 120
                and not any(ord(c) < 32 for c in topic['title'])
                and content_path(topic['source']).endswith('.md'), 'Invalid topic or unavailable profile')
        identity = (topic['profile'], topic['id'])
        require(identity not in identities, 'Duplicate topic')
        identities.add(identity)
        sources.add(topic['source'])
    require((('service', 'browser-client') in identities) == bool(browser_files(release['version'])),
            'Browser chapter must match the release inventory')
    for source in plan['assets']:
        content_path(source)
        require(source not in sources, 'Duplicate content asset')
        sources.add(source)
    return {'content/' + source for source in sources} | {'api/javadoc.jar'}


def load(config_path):
    config_path = Path(config_path)
    require(config_path.stat().st_size <= LIMIT, 'Preview configuration exceeds size bound')
    config_raw = config_path.read_bytes()
    config = decode(config_raw)
    fields(config, ('format', 'latestComplete', 'editions'), 'preview catalogue')
    require(type(config['format']) is int and config['format'] == 1 and config['latestComplete'] is None,
            'Only incomplete preview catalogues are supported')
    require(isinstance(config['editions'], list) and 1 <= len(config['editions']) <= 1000,
            'Invalid preview edition inventory')
    editions = []
    for entry in config['editions']:
        fields(entry, ('version', 'bundle', 'sha256', 'sourceCommit', 'javadocSha256', 'sourceReferences'),
               'preview edition pin')
        version = entry['version']
        require(matches(version, r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)'), 'Invalid edition version')
        require(matches(entry['sourceCommit'], '[0-9a-f]{40}'), 'Invalid retained source commit')
        require(all(matches(entry[key], '[0-9a-f]{64}') for key in ('sha256', 'javadocSha256')),
                'Invalid retained SHA-256')
        require(isinstance(entry['bundle'], str) and bool(entry['bundle']) and '\x00' not in entry['bundle'],
                'Invalid explicit bundle path')
        require(isinstance(entry['sourceReferences'], list) and len(entry['sourceReferences']) <= 10000,
                'Invalid source reference inventory')
        reference_paths = [content_path(source) for source in entry['sourceReferences']]
        require(len(set(reference_paths)) == len(reference_paths), 'Duplicate source reference')
        path = config_path.parent / entry['bundle']
        require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size <= LIMIT,
                'Expected bounded regular bundle')
        raw = path.read_bytes()
        require(digest(raw) == entry['sha256'], 'Bundle differs from its retained pin')
        files = unpack(raw)
        require('manifest.json' in files, 'Missing content manifest')
        manifest = decode(files.pop('manifest.json'))
        fields(manifest, ('format', 'release', 'plan', 'javadocTransform', 'files'), 'content manifest')
        require(type(manifest['format']) is int and manifest['format'] == 1
                and manifest['javadocTransform'] == 'none', 'Unsupported content manifest')
        plan, release = manifest['plan'], manifest['release']
        check_release(release)
        require(release['version'] == version and release['sourceCommit'] == entry['sourceCommit'],
                'Wrong edition provenance')
        expected = check_plan(plan, release)
        fields(manifest['files'], expected, 'content hash inventory')
        require(set(files) == expected, 'Unexpected or missing content')
        require(all(matches(pin, '[0-9a-f]{64}') for pin in manifest['files'].values()), 'Invalid content SHA-256')
        require(all(digest(raw) == manifest['files'][name] for name, raw in files.items()), 'Content inventory mismatch')
        api_raw = files['api/javadoc.jar']
        require(digest(api_raw) == entry['javadocSha256']
                and release['artifacts'][f'zooglass-embedded-{version}-javadoc.jar']['sha256'] == entry['javadocSha256'],
                'Original Javadoc differs')
        editions.append(Edition(version, entry['sha256'], manifest, files, unpack(api_raw, directories=True),
                                frozenset(reference_paths)))
    require(len({e.version for e in editions}) == len(editions), 'Duplicate edition inventory')
    return editions, digest(config_raw)
