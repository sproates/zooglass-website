"""Prepare complete pinned Pages artifacts and restore retained ones; never deploy."""
import argparse
from hashlib import file_digest
import http.client
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo, ZIP_STORED

from documentation.bundles import decode, digest, fields, path_name, require
from documentation.import_handoff import encoded, inventory, read_handoff

ROOT = Path(__file__).resolve().parent
CONFIG = 'documentation-production.json'
MAX_ARCHIVE = 1024 * 1024 * 1024
MAX_HANDOFF = 128 * 1024 * 1024
DOWNLOAD_HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}


def sha_file(path):
    require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size <= MAX_ARCHIVE, 'Expected bounded regular archive input')
    with path.open('rb') as source:
        return file_digest(source, 'sha256').hexdigest()


def read(path, limit=4 * 1024 * 1024):
    require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size <= limit, 'Expected bounded regular deployment input')
    with path.open('rb') as source:
        raw = source.read(limit + 1)
    require(len(raw) <= limit, 'Deployment input exceeds bound')
    return raw


def sha(value):
    require(isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value), 'Invalid retained SHA-256')
    return value


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()


def production_config(path):
    value = decode(read(path))
    fields(value, ('format', 'activation', 'handoff', 'stage', 'previousSiteManifestSha256', 'latestApproval'), 'production configuration')
    require(type(value['format']) is int and value['format'] == 1
            and value['stage'] in ('numbered', 'latest'), 'Invalid production stage')
    fields(value['activation'], ('path', 'sha256'), 'activation pin')
    fields(value['handoff'], ('url', 'sha256'), 'handoff download pin')
    relative = path_name(value['activation']['path'])
    require(relative.endswith('.json'), 'Activation must be a JSON control file')
    activation = path.parent / relative
    require(digest(read(activation)) == sha(value['activation']['sha256']), 'Activation pin differs')
    sha(value['handoff']['sha256'])
    active = decode(read(activation))
    if value['previousSiteManifestSha256'] is not None:
        sha(value['previousSiteManifestSha256'])
    if value['stage'] == 'latest':
        fields(value['latestApproval'], ('path', 'sha256'), 'latest approval pin')
        approval_raw = read(path.parent / path_name(value['latestApproval']['path']))
        approval = decode(approval_raw)
        require(digest(approval_raw) == sha(value['latestApproval']['sha256']), 'Latest approval pin differs')
        fields(approval, ('format', 'purpose', 'activationSha256', 'numberedSiteManifestSha256',
                          'numberedPublicReportSha256', 'hostingQualificationSha256', 'previous', 'version', 'releaseId', 'tag'), 'latest approval')
        require(type(approval['format']) is int and approval['format'] == 1
                and approval['purpose'] == 'documentation-latest-approval'
                and approval['activationSha256'] == value['activation']['sha256']
                and approval['version'] == active['version']
                and approval['previous'] == active['previous']
                and approval['releaseId'] == active['publication']['releaseId']
                and approval['tag'] == active['publication']['tag'], 'Latest approval differs from activation')
        sha(approval['numberedSiteManifestSha256'])
        sha(approval['numberedPublicReportSha256'])
        sha(approval['hostingQualificationSha256'])
    else:
        require(value['latestApproval'] is None, 'Numbered deployment cannot consume latest approval')
    require(isinstance(value['handoff']['url'], str) and re.fullmatch(
        r'https://github.com/sproates/zooglass/releases/download/v[0-9]+\.[0-9]+\.[0-9]+/zooglass-[0-9]+\.[0-9]+\.[0-9]+-documentation-handoff\.zip',
        value['handoff']['url']), 'Unexpected handoff download URL')
    version = active['version']
    require(value['handoff']['url'] == f'https://github.com/sproates/zooglass/releases/download/v{version}/zooglass-{version}-documentation-handoff.zip',
            'Handoff URL differs from activated release')
    return value, activation


def download(url, output, expected):
    """Fetch a pinned public handoff without credentials or proxy configuration."""
    sha(expected)
    for _ in range(4):
        parsed = urlsplit(url)
        require(parsed.scheme == 'https' and parsed.netloc in DOWNLOAD_HOSTS and not parsed.fragment,
                'Unexpected handoff download host')
        connection = http.client.HTTPSConnection(parsed.netloc, timeout=60)
        try:
            connection.request('GET', parsed.path + ('?' + parsed.query if parsed.query else ''),
                               headers={'User-Agent': 'ZooGlass-website'})
            response = connection.getresponse()
            if response.status == 302:
                url = response.getheader('Location', '')
                continue
            require(response.status == 200, 'Handoff download failed')
            size = 0
            with output.open('xb') as target:
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    require(size <= MAX_HANDOFF, 'Handoff download exceeds bound')
                    target.write(chunk)
            require(sha_file(output) == expected, 'Downloaded handoff differs from retained pin')
            return
        finally:
            connection.close()
    raise ValueError('Handoff redirects exceed bound')


def extract(archive, output, limit):
    require(archive.stat().st_size <= limit, 'Archive exceeds bound')
    with ZipFile(archive) as source:
        entries = source.infolist()
        require(1 <= len(entries) <= 100000 and sum(entry.file_size for entry in entries) <= limit,
                'Expanded archive exceeds bound')
        names = set()
        for entry in entries:
            name = path_name(entry.filename)
            require(not entry.is_dir() and name not in names and
                    ((entry.external_attr >> 16) & 0o170000) in (0, 0o100000), 'Unsafe archive entry')
            names.add(name)
        output.mkdir(parents=True, exist_ok=False)
        for entry in entries:
            target = output / entry.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open(entry) as origin, target.open('xb') as destination:
                shutil.copyfileobj(origin, destination)


def site_manifest(site):
    manifest = decode(read(site / 'site-deployment.json', 16 * 1024 * 1024))
    fields(manifest, ('format', 'baseUrl', 'rendererCommit', 'activationSha256', 'stage', 'latestComplete', 'files'),
           'site deployment manifest')
    require(type(manifest['format']) is int and manifest['format'] == 1
            and manifest['stage'] in ('legacy', 'numbered', 'latest')
            and isinstance(manifest['files'], dict), 'Invalid site manifest')
    actual = inventory(site)
    actual.pop('site-deployment.json')
    require(actual == manifest['files'], 'Complete site inventory differs')
    for name, pin in manifest['files'].items():
        path_name(name); sha(pin)
    return manifest


def freeze(site, output, source_commit):
    site, output = Path(site), Path(output)
    require(re.fullmatch('[0-9a-f]{40}', source_commit), 'Invalid deployment source commit')
    require(not output.resolve().is_relative_to(site.resolve()) and not site.resolve().is_relative_to(output.resolve()),
            'Recovery output and site must not overlap')
    manifest = site_manifest(site)
    output.mkdir(parents=True, exist_ok=False)
    archive_path = output / 'site.zip'
    expected = inventory(site)
    with ZipFile(archive_path, 'w', compression=ZIP_STORED) as archive:
        for name, pin in sorted(expected.items()):
            raw = read(site / name, MAX_ARCHIVE)
            require(digest(raw) == pin, 'Site changed during freeze')
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, raw)
    require(inventory(site) == expected and archive_path.stat().st_size <= MAX_ARCHIVE, 'Site changed or archive exceeds bound')
    receipt = {'format': 1, 'purpose': 'website-deployment-artifact', 'sourceCommit': source_commit, 'contentSourceCommit': source_commit,
               'archiveSha256': sha_file(archive_path), 'siteManifestSha256': expected['site-deployment.json'],
               'activationSha256': manifest['activationSha256'], 'stage': manifest['stage'],
               'latestComplete': manifest['latestComplete']}
    (output / 'archive-receipt.json').write_bytes(encoded(receipt))
    return receipt


def restore(archive, receipt_path, expected_pin, expected_source, output):
    sha(expected_pin)
    receipt = decode(read(receipt_path))
    fields(receipt, ('format', 'purpose', 'sourceCommit', 'contentSourceCommit', 'archiveSha256', 'siteManifestSha256',
                     'activationSha256', 'stage', 'latestComplete'), 'recovery receipt')
    require(type(receipt['format']) is int and receipt['format'] == 1
            and receipt['purpose'] == 'website-deployment-artifact'
            and receipt['sourceCommit'] == expected_source
            and re.fullmatch('[0-9a-f]{40}', expected_source)
            and isinstance(receipt['contentSourceCommit'], str)
            and re.fullmatch('[0-9a-f]{40}', receipt['contentSourceCommit'])
            and receipt['archiveSha256'] == expected_pin == sha_file(archive), 'Retained recovery identity differs')
    output = Path(output)
    require(not output.exists() and not output.is_symlink(), 'Recovery output must be new')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.restore-', dir=output.parent) as temporary:
        restored = Path(temporary) / 'site'
        extract(archive, restored, MAX_ARCHIVE)
        require(digest(read(restored / 'site-deployment.json', 16 * 1024 * 1024)) == receipt['siteManifestSha256'],
                'Retained deployment manifest differs')
        manifest = site_manifest(restored)
        require(all(manifest[key] == receipt[key] for key in ('activationSha256', 'stage', 'latestComplete')),
                'Retained deployment state differs')
        restored.rename(output)
    return receipt


def prepare(output, recovery, *, config=None, base='https://zooglass.io/', handoff_archive=None):
    """Build the whole current site. No config may disappear after activation."""
    from build import build
    output, recovery = Path(output), Path(recovery)
    config = Path(config) if config else ROOT / CONFIG
    require(not output.exists() and not output.is_symlink(), 'Deployment output must be new')
    require(not git('status', '--porcelain', '--untracked-files=normal'), 'Commit website changes before production preparation')
    source = git('rev-parse', 'HEAD')
    if not config.exists():
        require(not git('log', '--format=%H', '--diff-filter=A', 'HEAD', '--', CONFIG),
                'An enabled documentation catalogue cannot be removed')
        build(output, base)
        manifest = {'format': 1, 'baseUrl': base, 'rendererCommit': source, 'activationSha256': None,
                    'stage': 'legacy', 'latestComplete': None, 'files': inventory(output)}
        (output / 'site-deployment.json').write_bytes(encoded(manifest))
    else:
        value, activation = production_config(config)
        with tempfile.TemporaryDirectory(prefix='zooglass-site-inputs-') as temporary:
            working = Path(temporary)
            archive = working / 'handoff.zip'
            if handoff_archive:
                require(sha_file(Path(handoff_archive)) == value['handoff']['sha256'], 'Prepared handoff differs')
                shutil.copyfile(handoff_archive, archive)
            else:
                download(value['handoff']['url'], archive, value['handoff']['sha256'])
            inputs = working / 'inputs'
            extract(archive, inputs, MAX_HANDOFF)
            approved = decode(read(activation))
            catalogue = read_handoff(inputs, approved['documentation']['handoffSha256'])
            catalogue['editions'] = [entry | {'bundle': str(inputs / entry['bundle'])} for entry in catalogue['editions']]
            catalogue_path = working / 'documentation.json'
            catalogue_path.write_bytes(encoded(catalogue))
            build(output, base, catalogue_path, activation=activation,
                  activation_sha256=value['activation']['sha256'], stage=value['stage'], handoff=inputs)
            from documentation.validate import validate
            validate(output)
    require(git('rev-parse', 'HEAD') == source
            and not git('status', '--porcelain', '--untracked-files=normal'), 'Website source moved during preparation')
    return freeze(output, recovery, source)


def public_manifest(base='https://zooglass.io/'):
    parsed = urlsplit(base)
    require(parsed.scheme == 'https' and parsed.netloc == 'zooglass.io' and parsed.path in ('', '/')
            and not parsed.query and not parsed.fragment, 'Unexpected production host')
    connection = http.client.HTTPSConnection('zooglass.io', timeout=30)
    try:
        connection.request('GET', '/site-deployment.json', headers={'Cache-Control': 'no-cache', 'User-Agent': 'ZooGlass-website'})
        response = connection.getresponse()
        if response.status == 404:
            return None
        require(response.status == 200, 'Cannot inspect existing production deployment')
        raw = response.read(16 * 1024 * 1024 + 1)
        require(len(raw) <= 16 * 1024 * 1024, 'Public deployment manifest exceeds bound')
        decode(raw)
        return raw
    finally:
        connection.close()


def guard(site, *, config=None, previous_pin=None, rollback=False, current=None):
    """Compare observed production state immediately before the external Pages action."""
    target = Path(site)
    target_manifest = site_manifest(target)
    target_pin = sha_file(target / 'site-deployment.json')
    current = public_manifest() if current is None else current()
    if current is not None and digest(current) == target_pin:
        return 'already-observed'
    if rollback:
        sha(previous_pin)
        require(current is not None and digest(current) == previous_pin, 'Rollback starting deployment changed')
        return 'rollback-admitted'
    config = Path(config) if config else ROOT / CONFIG
    if config.exists():
        value, activation_path = production_config(config)
        require(target_manifest['activationSha256'] == value['activation']['sha256']
                and target_manifest['stage'] == value['stage'], 'Prepared deployment differs from production control')
        expected = value['previousSiteManifestSha256']
        require((current is None and expected is None) or (current is not None and digest(current) == expected),
                'Production deployment changed; reconcile before publication')
        active = decode(read(activation_path))
        observed = decode(current) if current is not None else {'stage': 'legacy', 'latestComplete': None}
        require(isinstance(observed, dict), 'Unexpected current deployment state')
        if value['stage'] == 'numbered':
            require(target_manifest['latestComplete'] == active['previous']['websiteLatest']
                    and observed.get('stage') in ('legacy', 'numbered', 'latest')
                    and observed.get('latestComplete') == target_manifest['latestComplete'],
                    'Numbered publication must preserve current latest')
        else:
            require(target_manifest['latestComplete'] == active['version'], 'Prepared latest state differs from activation')
            if observed.get('stage') == 'numbered':
                approval = decode(read(config.parent / value['latestApproval']['path']))
                require(current is not None and digest(current) == approval['numberedSiteManifestSha256']
                        and observed.get('activationSha256') == target_manifest['activationSha256']
                        and observed.get('latestComplete') == active['previous']['websiteLatest'],
                        'Latest promotion must start from its verified numbered deployment')
            else:
                require(observed.get('stage') == 'latest'
                        and observed.get('activationSha256') == target_manifest['activationSha256']
                        and observed.get('latestComplete') == target_manifest['latestComplete'],
                        'Maintenance must preserve the current activation and latest state')
    else:
        require(target_manifest['stage'] == 'legacy' and (current is None or decode(current).get('stage') == 'legacy'),
                'Normal deployment cannot remove activated documentation')
    return 'deployment-admitted'


def retain_restoration(archive, receipt, output, workflow_source):
    require(isinstance(workflow_source, str) and re.fullmatch('[0-9a-f]{40}', workflow_source), 'Invalid recovery workflow source')
    output.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(archive, output / 'site.zip')
    require(sha_file(output / 'site.zip') == receipt['archiveSha256'], 'Recovery archive changed')
    retained = receipt | {'sourceCommit': workflow_source}
    (output / 'archive-receipt.json').write_bytes(encoded(retained))
    return retained


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prepare_cmd = commands.add_parser('prepare')
    prepare_cmd.add_argument('--output', type=Path, required=True)
    prepare_cmd.add_argument('--recovery', type=Path, required=True)
    prepare_cmd.add_argument('--config', type=Path)
    prepare_cmd.add_argument('--handoff-archive', type=Path)
    restore_cmd = commands.add_parser('restore')
    for name in ('archive', 'receipt', 'output'):
        restore_cmd.add_argument('--' + name, type=Path, required=True)
    restore_cmd.add_argument('--sha256', required=True)
    restore_cmd.add_argument('--source', required=True)
    restore_cmd.add_argument('--recovery', type=Path)
    restore_cmd.add_argument('--workflow-source')
    guard_cmd = commands.add_parser('guard')
    guard_cmd.add_argument('--site', type=Path, required=True)
    guard_cmd.add_argument('--config', type=Path)
    guard_cmd.add_argument('--rollback', action='store_true')
    guard_cmd.add_argument('--previous-sha256')
    args = parser.parse_args()
    if args.command == 'guard':
        print(guard(args.site, config=args.config, rollback=args.rollback, previous_pin=args.previous_sha256))
        return
    result = (prepare(args.output, args.recovery, config=args.config, handoff_archive=args.handoff_archive)
              if args.command == 'prepare' else
              restore(args.archive, args.receipt, args.sha256, args.source, args.output))
    if args.command == 'restore' and args.recovery:
        result = retain_restoration(args.archive, result, args.recovery, args.workflow_source)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
