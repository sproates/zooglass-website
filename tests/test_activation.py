"""Pinned release authority changes presentation, never immutable bundle contents."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import build as site
from documentation import activation
from documentation.bundles import digest, load
from documentation.import_handoff import encoded, inventory, read_handoff
from documentation.validate import validate
from test_handoff_import import handoff


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.handoff, handoff_pin = handoff(self.root)
        config = read_handoff(self.handoff, handoff_pin)
        # Keep generated configuration outside the original handoff's closed inventory.
        self.config = self.root / 'catalogue.json'
        config['editions'] = [entry | {'bundle': 'handoff/' + entry['bundle']} for entry in config['editions']]
        self.config.write_bytes(encoded(config))
        entries = json.loads((self.handoff / 'handoff.json').read_text())['editions']
        self.value = {'format': 1, 'purpose': 'documentation-release-activation', 'version': '0.1.4',
            'sourceCommit': 'a' * 40, 'packageSha256': 'b' * 64, 'assetsManifestSha256': 'c' * 64,
            'admissionRequestSha256': 'd' * 64,
            'publication': {'repository': 'sproates/zooglass', 'releaseId': 42, 'tag': 'v0.1.4',
                'publishedAt': '2026-12-10T12:00:00Z', 'centralReportSha256': 'e' * 64,
                'serviceReportSha256': 'f' * 64, 'releaseIndexSha256': '1' * 64},
            'documentation': {'handoffSha256': handoff_pin, 'reviewSha256': '2' * 64, 'editions': entries},
            'previousActivationSha256': None, 'retainedPublications': {},
            'website': {'repository': 'sproates/zooglass-website', 'rendererCommit': '3' * 40},
            'previous': {'websiteLatest': None, 'githubLatest': {'id': 475678418, 'tag': 'embedded-v0.1.3'}}}
        self.path = self.root / 'activation.json'
        self.renderer = self.enterContext(patch.object(activation, 'verify_renderer'))

    def write(self):
        raw = encoded(self.value)
        self.path.write_bytes(raw)
        return digest(raw)

    def inspect(self, stage='numbered'):
        editions, _ = load(self.config)
        return activation.load_activation(self.path, self.write(), self.handoff, editions, stage)

    def build(self, name, stage='numbered'):
        output = self.root / name
        site.build(output, 'https://zooglass.io/', self.config, activation=self.path,
                   activation_sha256=self.write(), handoff=self.handoff, stage=stage)
        validate(output)
        return output

    def test_numbered_activation_is_indexable_and_preserves_original_bytes_without_latest(self):
        before = inventory(self.handoff)
        output = self.build('numbered')
        guide = (output / 'documentation/0.1.4/service/intro/index.html').read_text()
        api = (output / 'documentation/0.1.4/embedded/api/Type.html').read_text()
        for page in (guide, api):
            self.assertNotIn('Draft preview', page)
            self.assertNotIn('upcoming', page)
            self.assertNotIn('noindex', page)
            self.assertNotIn('Latest (', page)
        self.assertFalse((output / 'documentation/latest').exists())
        landing = (output / 'documentation/0.1.4/index.html').read_text()
        self.assertIn('https://github.com/sproates/zooglass/releases/download/v0.1.4/zooglass-0.1.4-service.zip', landing)
        old = (output / 'documentation/0.1.3/index.html').read_text()
        self.assertIn('https://repo.maven.apache.org/maven2/io/zooglass/zooglass-embedded/0.1.3/zooglass-embedded-0.1.3.jar', old)
        self.assertNotIn('Download service', old)
        self.assertEqual(inventory(self.handoff), before)
        editions, _ = load(self.config)
        for edition in editions:
            self.assertEqual((output / f'documentation/{edition.version}/original-javadoc.jar').read_bytes(),
                             edition.files['api/javadoc.jar'])
        self.assertEqual(editions[-1].release['status'], 'candidate')
        self.assertEqual(editions[-1].manifest['plan']['status'], 'preview')
        document = json.loads((output / 'documentation-deployment.json').read_text())
        self.assertEqual(document['format'], 2)
        self.assertFalse(document['preview'])
        self.assertIsNone(document['latestComplete'])
        full = json.loads((output / 'site-deployment.json').read_text())
        actual = inventory(output); actual.pop('site-deployment.json')
        self.assertEqual(full, {'format': 1, 'baseUrl': 'https://zooglass.io/', 'rendererCommit': '3' * 40,
            'activationSha256': digest(self.path.read_bytes()), 'stage': 'numbered', 'latestComplete': None,
            'files': actual})
        self.assertIn('index.html', full['files'])
        self.assertIn('documentation-deployment.json', full['files'])

    def test_numbered_preserves_previous_latest_then_latest_selects_target(self):
        self.value['previous']['websiteLatest'] = '0.1.3'
        numbered = self.build('numbered')
        latest = self.build('latest', 'latest')
        self.assertIn('0;url=/documentation/0.1.3/', (numbered / 'documentation/latest/index.html').read_text())
        self.assertIn('0;url=/documentation/0.1.4/', (latest / 'documentation/latest/index.html').read_text())
        for output, version in ((numbered, '0.1.3'), (latest, '0.1.4')):
            self.assertEqual(json.loads((output / 'site-deployment.json').read_text())['latestComplete'], version)
            self.assertIn(f'Version {version}', (output / 'documentation/index.html').read_text())
            for route in ('documentation/index.html', 'documentation/0.1.4/service/intro/index.html',
                          'documentation/0.1.3/embedded/api/Type.html'):
                page = (output / route).read_text()
                self.assertIn(f'<a href="/documentation/latest/">Latest ({version})</a>', page)

    def test_wrong_pin_and_partial_cli_options_fail_closed(self):
        editions, _ = load(self.config)
        self.write()
        with self.assertRaisesRegex(ValueError, 'independent pin'):
            activation.load_activation(self.path, '0' * 64, self.handoff, editions, 'numbered')
        with self.assertRaisesRegex(ValueError, 'requires documentation'):
            site.build(self.root / 'bad', 'https://zooglass.io/', self.config, activation=self.path)
        self.assertFalse((self.root / 'bad').exists())

    def test_rehashed_wrong_authority_and_identity_fields_are_rejected(self):
        original = deepcopy(self.value)
        mutations = [lambda v: v.update(format=True), lambda v: v.update(extra=True),
            lambda v: v.update(sourceCommit='0' * 40), lambda v: v.update(packageSha256='invalid'),
            lambda v: v['publication'].update(repository='other/repository'),
            lambda v: v['publication'].update(releaseId=True),
            lambda v: v['publication'].update(tag='v0.1.5'),
            lambda v: v['publication'].update(publishedAt='2026-99-10T12:00:00Z'),
            lambda v: v['documentation'].update(reviewSha256='invalid'),
            lambda v: v['documentation']['editions'][0].update(documentationRevision=True),
            lambda v: v['documentation']['editions'][0].update(javadocSha256='0' * 64),
            lambda v: v['previous'].update(websiteLatest='0.1.5'),
            lambda v: v['previous']['githubLatest'].update(id=True),
            lambda v: v['previous']['githubLatest'].update(tag='legacy\x7f'),
            lambda v: v['website'].update(repository='other/website')]
        for index, change in enumerate(mutations):
            self.value = deepcopy(original); change(self.value)
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.inspect()

    def test_missing_or_changed_handoff_cannot_be_substituted_by_matching_catalogue(self):
        self.value['documentation']['handoffSha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'Handoff SHA-256 differs'):
            self.inspect()

    def test_renderer_verification_failure_blocks_activation(self):
        self.renderer.side_effect = ValueError('Renderer bytes differ')
        with self.assertRaisesRegex(ValueError, 'Renderer bytes differ'):
            self.inspect()

    def test_handoff_manifest_is_rechecked_after_inventory_validation(self):
        def changing_handoff(path, pin):
            retained = read_handoff(path, pin)
            manifest = json.loads((path / 'handoff.json').read_text())
            manifest['requestSha256'] = '9' * 64
            (path / 'handoff.json').write_bytes(encoded(manifest))
            return retained
        with patch.object(activation, 'read_handoff', side_effect=changing_handoff):
            with self.assertRaisesRegex(ValueError, 'Handoff changed during activation'):
                self.inspect()

    def retained_release(self):
        prior = deepcopy(self.value)
        prior_pin = self.write()
        future_root = self.root / 'future'; future_root.mkdir()
        future, _ = handoff(future_root, ('0.1.3', '0.1.4', '0.1.5'))
        prior_entry = prior['documentation']['editions'][-1]
        for name in ('content.zip', 'manifest.json', 'SHA256SUMS'):
            shutil.copyfile(self.handoff / 'editions/0.1.4' / name, future / 'editions/0.1.4' / name)
        retained = json.loads((future / 'handoff.json').read_text())
        retained['editions'][1] = prior_entry
        raw = encoded(retained); (future / 'handoff.json').write_bytes(raw)
        self.handoff = future
        config = read_handoff(future, digest(raw))
        config['editions'] = [entry | {'bundle': 'future/handoff/' + entry['bundle']} for entry in config['editions']]
        self.config.write_bytes(encoded(config))
        self.value.update(version='0.1.5', packageSha256='4' * 64, assetsManifestSha256='5' * 64,
                          previousActivationSha256=prior_pin)
        self.value['publication'].update(releaseId=43, tag='v0.1.5')
        self.value['documentation'].update(handoffSha256=digest(raw), editions=retained['editions'])
        self.value['previous'] = {'websiteLatest': '0.1.4', 'githubLatest': {'id': 42, 'tag': 'v0.1.4'}}
        self.value['retainedPublications'] = {'0.1.4': {'activationSha256': prior_pin,
            'sourceCommit': prior['sourceCommit'], 'packageSha256': prior['packageSha256'],
            'assetsManifestSha256': prior['assetsManifestSha256'], 'publication': prior['publication'],
            'edition': prior_entry}}
        return prior_entry

    def test_next_release_preserves_combined_edition_and_its_download_links(self):
        prior_entry = self.retained_release()
        output = self.build('future-numbered')
        old = (output / 'documentation/0.1.4/index.html').read_text()
        new = (output / 'documentation/0.1.5/index.html').read_text()
        self.assertIn('releases/download/v0.1.4/zooglass-0.1.4-service.zip', old)
        self.assertNotIn('releases/download/v0.1.5/', old)
        self.assertNotIn('browser-client', old)
        self.assertIn('/documentation/0.1.5/service/browser-client/#downloads', new)
        page = (output / 'documentation/0.1.5/service/browser-client/index.html').read_text()
        for extension in ('zip', 'tgz'):
            self.assertIn('releases/download/v0.1.5/zooglass-browser-0.1.5.' + extension, page)
        self.assertIn('npm install @zooglass/browser@0.1.5', page)
        self.assertEqual(2, page.count('<summary>SHA-256</summary>'))
        self.assertIn('releases/download/v0.1.5/zooglass-0.1.5-service.zip', new)
        self.assertIn('0;url=/documentation/0.1.4/', (output / 'documentation/latest/index.html').read_text())
        deployment = json.loads((output / 'documentation-deployment.json').read_text())
        self.assertEqual(deployment['editions']['0.1.4']['bundleSha256'], prior_entry['sha256'])
        self.assertEqual(load(self.config)[0][1].release['status'], 'candidate')

    def test_retained_combined_authority_cannot_be_missing_or_silently_revised(self):
        self.retained_release()
        original = deepcopy(self.value)
        mutations = [lambda v: v.update(previousActivationSha256=None),
                     lambda v: v.update(retainedPublications={}),
                     lambda v: v['retainedPublications']['0.1.4']['edition'].update(documentationRevision=2),
                     lambda v: v['retainedPublications']['0.1.4']['publication'].update(tag='v0.1.5'),
                     lambda v: v['retainedPublications']['0.1.4']['publication'].update(releaseId=43),
                     lambda v: v['retainedPublications']['0.1.4'].update(sourceCommit='0' * 40)]
        for index, change in enumerate(mutations):
            self.value = deepcopy(original); change(self.value)
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.inspect()


class RendererIdentityTests(unittest.TestCase):
    def test_pinned_source_allows_control_only_head_but_not_changed_or_missing_renderer(self):
        sources = {'documentation/render.py': b'renderer', 'build.py': b'build'}
        def git(command, **kwargs):
            args = command[3:]
            if args[0] == 'rev-parse': return ('a' * 40 + '\n').encode()
            if args[0] == 'ls-tree': return b'documentation/render.py\n'
            return sources[args[1].split(':', 1)[1]]
        with patch('documentation.render.renderer_sources', return_value={n: digest(raw) for n, raw in sources.items()}), \
                patch.object(activation.subprocess, 'check_output', side_effect=git):
            activation.verify_renderer('a' * 40)
            sources['build.py'] = b'changed pinned bytes'
            with self.assertRaisesRegex(ValueError, 'Renderer bytes differ'):
                activation.verify_renderer('a' * 40)
        with patch('documentation.render.renderer_sources', return_value={'build.py': digest(b'build')}), \
                patch.object(activation.subprocess, 'check_output', side_effect=git):
            with self.assertRaisesRegex(ValueError, 'inventory differs'):
                activation.verify_renderer('a' * 40)


if __name__ == '__main__':
    unittest.main()
