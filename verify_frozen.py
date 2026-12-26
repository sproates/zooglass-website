"""Rebuild the released website while the next documentation renderer is in preview."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from deployment import ROOT, CONFIG, decode, digest, encoded, fields, git, read, require, sha, site_manifest


def check_source(control):
    fields(control, ('sourceCommit', 'siteManifestSha256', 'catalogueSha256'), 'production freeze')
    source = control['sourceCommit']
    require(isinstance(source, str) and re.fullmatch('[0-9a-f]{40}', source), 'Invalid production source')
    sha(control['siteManifestSha256'])
    sha(control['catalogueSha256'])
    git('merge-base', '--is-ancestor', source, 'HEAD')
    require(not git('diff', '--name-only', source, 'HEAD', '--', CONFIG, 'documentation/releases',
                    'src', 'site_layout.py', 'build.py', 'requirements-docs.txt'),
            'Production inputs changed during preview. Review the activation and remove the freeze.')
    return source


def compare(site, control):
    # Verify every file before comparing the two manifests. The released
    # renderer hashed temporary absolute bundle paths in its catalogue.
    # Substitute that one retained field in memory only for the comparison.
    manifest = site_manifest(site)
    docs = decode(read(site / 'documentation-deployment.json'))
    sha(docs['catalogueSha256'])
    docs['catalogueSha256'] = control['catalogueSha256']
    manifest['files']['documentation-deployment.json'] = digest(encoded(docs))
    require(digest(encoded(manifest)) == control['siteManifestSha256'], 'Rebuilt site differs from production')


def verify():
    control = decode(read(ROOT / 'production-freeze.json'))
    source = check_source(control)
    with tempfile.TemporaryDirectory() as directory:
        checkout = Path(directory) / 'released'
        site = Path(directory) / 'site'
        git('worktree', 'add', '--detach', str(checkout), source)
        try:
            subprocess.run([sys.executable, 'deployment.py', 'prepare', '--output', site,
                            '--recovery', Path(directory) / 'recovery'], cwd=checkout, check=True)
            compare(site, control)
        finally:
            git('worktree', 'remove', str(checkout))


if __name__ == '__main__':
    verify()
