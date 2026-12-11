"""Complete artifact preservation and refused recovery; no builds, downloads or deploys."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import deployment as d
import deployment_origin as origin


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.site = self.root / 'site'
        self.site.mkdir()
        (self.site / 'index.html').write_text('<h1>Fixture</h1>')
        (self.site / 'documentation/0.1.3').mkdir(parents=True)
        (self.site / 'documentation/0.1.3/index.html').write_text('Retained edition')
        self.manifest = {'format': 1, 'baseUrl': 'https://zooglass.io/', 'rendererCommit': 'a' * 40,
                         'activationSha256': 'b' * 64, 'stage': 'numbered', 'latestComplete': None,
                         'files': d.inventory(self.site)}
        (self.site / 'site-deployment.json').write_bytes(d.encoded(self.manifest))
        self.recovery = self.root / 'recovery'

    def freeze(self):
        return d.freeze(self.site, self.recovery, 'a' * 40)

    def test_freeze_and_restore_preserve_every_file_and_prior_editions(self):
        receipt = self.freeze()
        second = d.freeze(self.site, self.root / 'second', 'a' * 40)
        self.assertEqual(receipt, second)
        restored = self.root / 'restored'
        d.restore(self.recovery / 'site.zip', self.recovery / 'archive-receipt.json',
                  receipt['archiveSha256'], 'a' * 40, restored)
        self.assertEqual(d.inventory(restored), d.inventory(self.site))
        retained = d.retain_restoration(self.recovery / 'site.zip', receipt, self.root / 'next', 'c' * 40)
        self.assertEqual(retained['contentSourceCommit'], 'a' * 40)
        self.assertEqual(retained['sourceCommit'], 'c' * 40)
        self.assertEqual(retained['archiveSha256'], receipt['archiveSha256'])

    def test_wrong_pin_source_missing_or_changed_content_cannot_restore(self):
        receipt = self.freeze()
        args = (self.recovery / 'site.zip', self.recovery / 'archive-receipt.json')
        for pin, source in [('0' * 64, 'a' * 40), (receipt['archiveSha256'], 'c' * 40)]:
            with self.subTest(pin=pin, source=source), self.assertRaisesRegex(ValueError, 'identity'):
                d.restore(*args, pin, source, self.root / 'refused')
        (self.site / 'documentation/0.1.3/index.html').unlink()
        with self.assertRaisesRegex(ValueError, 'inventory'):
            d.freeze(self.site, self.root / 'changed', 'a' * 40)
        self.assertFalse((self.root / 'refused').exists())

    def test_unsafe_archive_never_writes_outside_destination(self):
        archive = self.root / 'unsafe.zip'
        with ZipFile(archive, 'w') as output:
            output.writestr('../outside', 'bad')
        with self.assertRaises(ValueError):
            d.extract(archive, self.root / 'result', d.MAX_ARCHIVE)
        self.assertFalse((self.root / 'outside').exists())
        self.assertFalse((self.root / 'result').exists())

    def test_guard_refuses_unexpected_current_and_allows_exact_repeat(self):
        raw = (self.site / 'site-deployment.json').read_bytes()
        self.assertEqual(d.guard(self.site, rollback=True, previous_pin='c' * 64, current=lambda: raw), 'already-observed')
        with self.assertRaisesRegex(ValueError, 'starting deployment'):
            d.guard(self.site, rollback=True, previous_pin='c' * 64, current=lambda: b'{}')
        self.assertEqual(d.guard(self.site, rollback=True, previous_pin=d.digest(b'{}'), current=lambda: b'{}'), 'rollback-admitted')
        with self.assertRaisesRegex(ValueError, 'remove activated'):
            d.guard(self.site, config=self.root / 'absent.json', current=lambda: b'{}')

    def test_numbered_guard_checks_retained_predecessor_and_exact_repeat(self):
        config = self.root / 'production.json'
        config.write_text('{}')
        control = {'activation': {'sha256': 'b' * 64}, 'stage': 'numbered',
                   'previousSiteManifestSha256': None}
        activation = self.root / 'activation.json'
        activation.write_bytes(d.encoded({'version': '0.1.4', 'previous': {'websiteLatest': None}}))
        observed = d.encoded({'stage': 'legacy', 'latestComplete': None})
        with patch.object(d, 'production_config', return_value=(control, activation)):
            self.assertEqual(d.guard(self.site, config=config, current=lambda: None), 'deployment-admitted')
            with self.assertRaisesRegex(ValueError, 'changed; reconcile'):
                d.guard(self.site, config=config, current=lambda: b'{}')
            control['previousSiteManifestSha256'] = d.digest(observed)
            self.assertEqual(d.guard(self.site, config=config, current=lambda: observed), 'deployment-admitted')

    def test_failed_render_does_not_freeze_or_publish_partial_output(self):
        with patch.object(d, 'git', side_effect=['', 'a' * 40, '']), \
                patch('build.build', side_effect=ValueError('fixture rendering failure')), patch.object(d, 'freeze') as frozen:
            with self.assertRaisesRegex(ValueError, 'rendering failure'):
                d.prepare(self.root / 'failed-site', self.root / 'failed-recovery', config=self.root / 'absent.json')
            frozen.assert_not_called()
        self.assertFalse((self.root / 'failed-recovery').exists())

    def test_enabled_catalogue_cannot_disappear_on_normal_build(self):
        with patch.object(d, 'git', side_effect=['', 'a' * 40, 'past-enable-commit']), \
                patch('build.build') as build:
            with self.assertRaisesRegex(ValueError, 'cannot be removed'):
                d.prepare(self.root / 'new-site', self.root / 'new-recovery', config=self.root / 'absent.json')
            build.assert_not_called()

    def test_latest_stage_requires_matching_pinned_numbered_approval(self):
        activation = {'version': '0.1.4', 'previous': {'websiteLatest': None, 'githubLatest': {'id': 7, 'tag': 'embedded-v0.1.3'}},
                      'publication': {'releaseId': 8, 'tag': 'v0.1.4'}}
        raw = d.encoded(activation)
        (self.root / 'activation.json').write_bytes(raw)
        config = {'format': 1, 'activation': {'path': 'activation.json', 'sha256': d.digest(raw)},
                  'handoff': {'url': 'https://github.com/sproates/zooglass/releases/download/v0.1.4/zooglass-0.1.4-documentation-handoff.zip',
                              'sha256': 'c' * 64}, 'stage': 'latest', 'previousSiteManifestSha256': 'd' * 64, 'latestApproval': None}
        path = self.root / 'production.json'
        path.write_bytes(d.encoded(config))
        with self.assertRaisesRegex(ValueError, 'latest approval'):
            d.production_config(path)
        approval = {'format': 1, 'purpose': 'documentation-latest-approval', 'activationSha256': d.digest(raw),
                    'numberedSiteManifestSha256': 'd' * 64, 'numberedPublicReportSha256': 'e' * 64, 'hostingQualificationSha256': 'f' * 64,
                    'previous': activation['previous'], 'version': '0.1.4', 'releaseId': 8, 'tag': 'v0.1.4'}
        approval_raw = d.encoded(approval)
        (self.root / 'approval.json').write_bytes(approval_raw)
        config['latestApproval'] = {'path': 'approval.json', 'sha256': d.digest(approval_raw)}
        path.write_bytes(d.encoded(config))
        self.assertEqual(d.production_config(path)[0]['stage'], 'latest')
        config['previousSiteManifestSha256'] = 'f' * 64
        path.write_bytes(d.encoded(config))
        self.assertEqual(d.production_config(path)[0]['previousSiteManifestSha256'], 'f' * 64)
        approval['releaseId'] = 99
        approval_raw = d.encoded(approval)
        (self.root / 'approval.json').write_bytes(approval_raw)
        config['latestApproval']['sha256'] = d.digest(approval_raw)
        path.write_bytes(d.encoded(config))
        with self.assertRaisesRegex(ValueError, 'differs from activation'):
            d.production_config(path)


class PublicationMaintenanceTests(unittest.TestCase):
    setUp = DeploymentTests.setUp

    def controls(self, current, *, stage='latest', numbered_pin='d' * 64):
        activation = {'version': '0.1.4', 'previous': {'websiteLatest': None, 'githubLatest': {'id': 7, 'tag': 'embedded-v0.1.3'}},
                      'publication': {'releaseId': 8, 'tag': 'v0.1.4'}}
        raw = d.encoded(activation)
        (self.root / 'activation.json').write_bytes(raw)
        self.manifest.update(activationSha256=d.digest(raw), stage=stage, latestComplete='0.1.4' if stage == 'latest' else None)
        (self.site / 'site-deployment.json').write_bytes(d.encoded(self.manifest))
        approval = {'format': 1, 'purpose': 'documentation-latest-approval', 'activationSha256': d.digest(raw),
                    'numberedSiteManifestSha256': numbered_pin, 'numberedPublicReportSha256': 'e' * 64,
                    'hostingQualificationSha256': 'f' * 64, 'previous': activation['previous'],
                    'version': '0.1.4', 'releaseId': 8, 'tag': 'v0.1.4'}
        approval_raw = d.encoded(approval)
        (self.root / 'approval.json').write_bytes(approval_raw)
        control = {'format': 1, 'activation': {'path': 'activation.json', 'sha256': d.digest(raw)},
                   'handoff': {'url': 'https://github.com/sproates/zooglass/releases/download/v0.1.4/zooglass-0.1.4-documentation-handoff.zip',
                               'sha256': 'c' * 64}, 'stage': stage,
                   'previousSiteManifestSha256': d.digest(current),
                   'latestApproval': {'path': 'approval.json', 'sha256': d.digest(approval_raw)} if stage == 'latest' else None}
        path = self.root / 'production.json'
        path.write_bytes(d.encoded(control))
        return path, control

    def current(self, stage, latest, activation=None):
        # Distinct product-page bytes make this a new deployment, not exact-repeat reconciliation.
        value = self.manifest | {'stage': stage, 'latestComplete': latest,
                                 'files': self.manifest['files'] | {'index.html': '0' * 64}}
        if activation is not None:
            value['activationSha256'] = activation
        return d.encoded(value)

    def test_product_page_update_retains_prior_latest_approval(self):
        placeholder = self.current('latest', '0.1.4')
        path, control = self.controls(placeholder)
        current = self.current('latest', '0.1.4')
        control['previousSiteManifestSha256'] = d.digest(current)
        path.write_bytes(d.encoded(control))
        self.assertEqual(d.guard(self.site, config=path, current=lambda: current), 'deployment-admitted')

    def test_initial_latest_transition_requires_original_verified_numbered_site(self):
        path, control = self.controls(self.current('numbered', None))
        current = self.current('numbered', None)
        path, control = self.controls(current, numbered_pin=d.digest(current))
        self.assertEqual(d.guard(self.site, config=path, current=lambda: current), 'deployment-admitted')
        wrong = self.current('numbered', None, '9' * 64)
        control['previousSiteManifestSha256'] = d.digest(wrong)
        path.write_bytes(d.encoded(control))
        with self.assertRaisesRegex(ValueError, 'verified numbered'):
            d.guard(self.site, config=path, current=lambda: wrong)

    def test_old_latest_approval_cannot_overwrite_newer_activation(self):
        newer = self.current('latest', '0.1.5', '9' * 64)
        path, _ = self.controls(newer)
        with self.assertRaisesRegex(ValueError, 'latest state'):
            d.guard(self.site, config=path, current=lambda: newer)

    def test_numbered_publication_cannot_reset_an_existing_latest(self):
        current = self.current('latest', '0.1.4', '9' * 64)
        path, _ = self.controls(current, stage='numbered')
        with self.assertRaisesRegex(ValueError, 'preserve current latest'):
            d.guard(self.site, config=path, current=lambda: current)

    def test_stale_product_update_still_requires_exact_previous_deployment(self):
        path, _ = self.controls(self.current('latest', '0.1.4'))
        changed = self.current('latest', '0.1.4')
        with self.assertRaisesRegex(ValueError, 'changed; reconcile'):
            d.guard(self.site, config=path, current=lambda: changed)


class OriginTests(unittest.TestCase):
    def setUp(self):
        self.run = {'id': 17, 'path': origin.WORKFLOW, 'head_branch': 'main', 'event': 'push',
                    'status': 'completed', 'conclusion': 'success', 'head_sha': 'a' * 40,
                    'repository': {'full_name': origin.REPOSITORY}, 'head_repository': {'full_name': origin.REPOSITORY}}
        self.jobs = {'total_count': 1, 'jobs': [{'name': 'deploy', 'conclusion': 'success'}]}
        self.artifacts = {'total_count': 1, 'artifacts': [{'name': 'site-recovery', 'expired': False, 'id': 99}]}

    def fetch(self, path):
        return self.jobs if '/jobs?' in path else self.artifacts if '/artifacts?' in path else self.run

    def test_only_successful_same_workflow_production_artifact_is_admitted(self):
        self.assertEqual(origin.verify('17', fetch=self.fetch), {'runId': 17, 'sourceCommit': 'a' * 40, 'artifactId': 99})
        for key, value in [('path', '.github/workflows/other.yml'), ('head_branch', 'feature/unreviewed'),
                           ('event', 'pull_request'), ('conclusion', 'failure'), ('status', 'in_progress')]:
            old = deepcopy(self.run)
            self.run[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'successful production'):
                origin.verify('17', fetch=self.fetch)
            self.run = old
        self.jobs['jobs'][0]['conclusion'] = 'skipped'
        with self.assertRaisesRegex(ValueError, 'did not complete'):
            origin.verify('17', fetch=self.fetch)
        self.jobs['jobs'][0]['conclusion'] = 'success'
        self.artifacts['artifacts'][0]['expired'] = True
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            origin.verify('17', fetch=self.fetch)


if __name__ == '__main__':
    unittest.main()
