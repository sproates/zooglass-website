"""Import a pinned documentation handoff into an atomic, verified local preview."""
import argparse
import json
from hashlib import file_digest
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
from urllib.parse import urlsplit

from .bundles import LIMIT, decode, digest, fields, load, require, unpack
from .validate import validate

ROOT = Path(__file__).resolve().parents[1]


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def regular(path):
    require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size <= LIMIT,
            'Expected bounded regular file: ' + str(path))
    return path.read_bytes()


def inventory(root, *, hash_files=True):
    """Include directories in validation, but hash only regular files."""
    require(root.is_dir() and not root.is_symlink(), 'Expected regular directory')
    result = {}
    for path in root.rglob('*'):
        mode = path.lstat().st_mode
        require(stat.S_ISREG(mode) or stat.S_ISDIR(mode), 'Unexpected non-regular entry')
        if stat.S_ISREG(mode):
            pin = ''
            if hash_files:
                with path.open('rb') as stream:
                    pin = file_digest(stream, 'sha256').hexdigest()
            result[path.relative_to(root).as_posix()] = pin
    return result


def read_handoff(root, pin):
    actual = inventory(root, hash_files=False)
    raw = regular(root / 'handoff.json')
    require(digest(raw) == pin, 'Handoff SHA-256 differs')
    manifest = decode(raw)
    fields(manifest, ('format', 'purpose', 'catalogueSha256', 'requestSha256', 'editions'), 'handoff')
    require(type(manifest['format']) is int and manifest['format'] == 1
            and manifest['purpose'] == 'documentation-preview', 'Expected preview handoff')
    for key in ('catalogueSha256', 'requestSha256'):
        require(isinstance(manifest[key], str) and re.fullmatch('[0-9a-f]{64}', manifest[key]), 'Invalid handoff hash')
    entries = manifest['editions']
    require(isinstance(entries, list) and 1 <= len(entries) <= 32, 'Invalid edition count')
    expected, versions, config = {'handoff.json'}, [], []
    for entry in entries:
        fields(entry, ('version', 'bundle', 'sha256', 'sourceCommit', 'guideSourceCommit',
                       'documentationRevision', 'javadocSha256', 'sourceReferences'), 'handoff edition')
        version = entry['version']
        require(isinstance(version, str) and re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', version), 'Invalid version')
        versions.append(tuple(map(int, version.split('.'))))
        prefix = 'editions/' + version + '/'
        require(entry['bundle'] == prefix + 'content.zip', 'Unexpected bundle path')
        bundle = regular(root / entry['bundle'])
        require(digest(bundle) == entry['sha256'], 'Bundle SHA-256 differs')
        contents = unpack(bundle)
        require(regular(root / prefix / 'manifest.json') == contents['manifest.json'], 'Manifest sidecar differs')
        require(regular(root / prefix / 'SHA256SUMS') == (entry['sha256'] + '  content.zip\n').encode(), 'Checksum sidecar differs')
        inner = decode(contents['manifest.json'])
        require(inner['plan']['guideSourceCommit'] == entry['guideSourceCommit']
                and type(entry['documentationRevision']) is int
                and inner['plan']['documentationRevision'] == entry['documentationRevision'], 'Guide identity differs')
        expected.update(prefix + name for name in ('content.zip', 'manifest.json', 'SHA256SUMS'))
        config.append({key: entry[key] for key in ('version', 'bundle', 'sha256', 'sourceCommit', 'javadocSha256', 'sourceReferences')})
    require(versions == sorted(set(versions)), 'Editions must be unique and ordered')
    require(set(actual) == expected, 'Handoff inventory differs')
    expected_dirs = {'editions'} | {'editions/' + entry['version'] for entry in entries}
    require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_dir()} == expected_dirs,
            'Handoff directory inventory differs')
    return {'format': 1, 'latestComplete': None, 'editions': config}


def website_identity():
    def git(*args):
        return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()
    require(not git('status', '--porcelain', '--untracked-files=normal'), 'Commit website changes before importing')
    return git('rev-parse', 'HEAD')


def verify_existing(output, identity, config):
    receipt = decode(regular(output / 'preview-receipt.json'))
    fields(receipt, (*identity, 'files'), 'preview receipt')
    require(all(receipt[key] == value for key, value in identity.items()), 'Existing preview identity differs')
    actual = inventory(output)
    actual.pop('preview-receipt.json')
    require(actual == receipt['files'], 'Existing preview files differ')
    retained = read_handoff(output / 'inputs', identity['handoffSha256'])
    require(preview_config(retained) == config, 'Retained handoff differs')
    require(regular(output / 'documentation.json') == encoded(config), 'Retained configuration differs')
    editions, config_pin = load(output / 'documentation.json')
    from .render import renderer_sources
    deployment = decode(regular(output / 'site/documentation-deployment.json'))
    expected_editions = {e.version: {'bundleSha256': e.pin,
                         'originalJavadocSha256': digest(e.files['api/javadoc.jar'])} for e in editions}
    require(deployment['format'] == 1 and deployment['preview'] is True
            and deployment['catalogueSha256'] == config_pin
            and deployment['editions'] == expected_editions
            and deployment['rendererSources'] == renderer_sources(), 'Rendered provenance differs')
    validate(output / 'site')
    return receipt


def preview_config(config):
    return config | {'editions': [entry | {'bundle': 'inputs/' + entry['bundle']}
                                  for entry in config['editions']]}


def import_preview(handoff, pin, output, base):
    handoff, output = Path(handoff).absolute(), Path(output).absolute()
    require(not output.resolve().is_relative_to(handoff.resolve())
            and not handoff.resolve().is_relative_to(output.resolve()), 'Handoff and output must not overlap')
    base = base.rstrip('/') + '/'
    url = urlsplit(base)
    require(url.scheme in ('http', 'https') and url.netloc and not url.query and not url.fragment
            and not url.username and not url.password, 'Expected HTTP preview base URL')
    config = preview_config(read_handoff(handoff, pin))
    identity = {'format': 1, 'status': 'preview-verified', 'handoffSha256': pin,
                'websiteCommit': website_identity(), 'base': base}
    if output.exists() or output.is_symlink():
        return verify_existing(output, identity, config)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.' + output.name + '-', dir=output.parent) as temporary:
        staging = Path(temporary) / 'result'
        shutil.copytree(handoff, staging / 'inputs', symlinks=True)
        read_handoff(staging / 'inputs', pin)
        config_path = staging / 'documentation.json'
        config_path.write_bytes(encoded(config))
        load(config_path)  # Validate product identities and original Javadoc before rendering.
        from build import build
        build(staging / 'site', base, config_path)
        validate(staging / 'site')
        require(website_identity() == identity['websiteCommit'], 'Website changed during import')
        receipt = identity | {'files': inventory(staging)}
        (staging / 'preview-receipt.json').write_bytes(encoded(receipt))
        require(not output.exists() and not output.is_symlink(), 'Preview output appeared during import')
        staging.rename(output)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--handoff', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--base', required=True)
    args = parser.parse_args()
    receipt = import_preview(args.handoff, args.sha256, args.output, args.base)
    print(receipt['status'] + ': ' + str(args.output / 'site'))


if __name__ == '__main__':
    main()
