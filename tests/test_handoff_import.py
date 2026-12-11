"""Pinned handoff admission, atomic preview creation and verified resume."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from documentation.bundles import digest, unpack
from documentation.import_handoff import encoded, import_preview, read_handoff
from test_documentation import fixture


def handoff(root, versions=('0.1.3', '0.1.4')):
    source = root / 'source'
    source.mkdir()
    config = json.loads(fixture(source, versions).read_text())
    target = root / 'handoff'
    target.mkdir()
    entries = []
    for entry in config['editions']:
        raw = (source / entry['bundle']).read_bytes()
        manifest = unpack(raw)['manifest.json']
        prefix = 'editions/' + entry['version'] + '/'
        directory = target / prefix
        directory.mkdir(parents=True)
        (directory / 'content.zip').write_bytes(raw)
        (directory / 'manifest.json').write_bytes(manifest)
        (directory / 'SHA256SUMS').write_text(digest(raw) + '  content.zip\n')
        entries.append(entry | {'bundle': prefix + 'content.zip', 'guideSourceCommit': 'a' * 40,
                                'documentationRevision': 1})
    raw = encoded({'format': 1, 'purpose': 'documentation-preview', 'catalogueSha256': 'b' * 64,
                   'requestSha256': 'c' * 64, 'editions': entries})
    (target / 'handoff.json').write_bytes(raw)
    return target, digest(raw)


class HandoffImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.handoff, self.pin = handoff(self.root)
        self.output = self.root / 'preview'
        identity = patch('documentation.import_handoff.website_identity', return_value='d' * 40)
        identity.start()
        self.addCleanup(identity.stop)

    def run_import(self):
        return import_preview(self.handoff, self.pin, self.output, 'https://preview.example/')

    def test_real_build_and_resume_without_rendering(self):
        receipt = self.run_import()
        self.assertEqual('preview-verified', receipt['status'])
        self.assertTrue((self.output / 'site/documentation/0.1.4/index.html').is_file())
        self.assertFalse((self.output / 'site/documentation/latest').exists())
        with patch('build.build', side_effect=AssertionError('must reuse')):
            self.assertEqual(receipt, self.run_import())

    def test_failed_render_leaves_no_output_and_retry_succeeds(self):
        with patch('build.build', side_effect=RuntimeError('interrupted')):
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                self.run_import()
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.root.glob('.preview-*')))
        self.run_import()

    def test_changed_completed_preview_is_rejected(self):
        self.run_import()
        (self.output / 'site/index.html').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'files differ'):
            self.run_import()

    def test_conflicting_completed_identity_is_rejected(self):
        self.run_import()
        with self.assertRaisesRegex(ValueError, 'identity differs'):
            import_preview(self.handoff, self.pin, self.output, 'https://other.example/')

    def test_pin_and_sidecars_are_checked(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256 differs'):
            read_handoff(self.handoff, '0' * 64)
        (self.handoff / 'editions/0.1.3/manifest.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'sidecar differs'):
            self.run_import()
        self.assertFalse(self.output.exists())

    def test_unexpected_files_and_symlinks_are_rejected(self):
        extra = self.handoff / 'extra'
        extra.write_text('unlisted')
        with self.assertRaisesRegex(ValueError, 'inventory differs'):
            self.run_import()
        extra.unlink()
        extra.symlink_to(self.root / 'source')
        with self.assertRaisesRegex(ValueError, 'non-regular'):
            self.run_import()

    def test_rehashed_invalid_product_identity_is_rejected_before_build(self):
        manifest = json.loads((self.handoff / 'handoff.json').read_text())
        manifest['editions'][0]['sourceCommit'] = 'e' * 40
        raw = encoded(manifest)
        (self.handoff / 'handoff.json').write_bytes(raw)
        self.pin = digest(raw)
        with patch('build.build', side_effect=AssertionError('must not build')):
            with self.assertRaises(ValueError):
                self.run_import()
        self.assertFalse(self.output.exists())

    def test_overlapping_output_is_rejected_before_copy(self):
        with patch('shutil.copytree', side_effect=AssertionError('must not copy')):
            with self.assertRaisesRegex(ValueError, 'must not overlap'):
                import_preview(self.handoff, self.pin, self.handoff / 'preview', 'https://preview.example/')

    def test_rehashed_receipt_cannot_admit_substituted_inputs(self):
        self.run_import()
        bundle = self.output / 'inputs/editions/0.1.3/content.zip'
        bundle.write_bytes(b'changed')
        receipt_path = self.output / 'preview-receipt.json'
        receipt = json.loads(receipt_path.read_text())
        receipt['files']['inputs/editions/0.1.3/content.zip'] = digest(b'changed')
        receipt_path.write_bytes(encoded(receipt))
        with self.assertRaisesRegex(ValueError, 'SHA-256 differs'):
            self.run_import()

    def test_oversized_bundle_rejected_without_reading(self):
        original = Path.read_bytes
        def guarded(path):
            if path.name == 'content.zip':
                raise AssertionError('oversized bundle must not be read')
            return original(path)
        manifest_size = (self.handoff / 'handoff.json').stat().st_size
        bundle = self.handoff / 'editions/0.1.3/content.zip'
        with bundle.open('ab') as stream:
            stream.write(b'x' * (manifest_size + 1))
        with patch('documentation.import_handoff.LIMIT', manifest_size), patch.object(Path, 'read_bytes', guarded):
            with self.assertRaisesRegex(ValueError, 'bounded regular'):
                self.run_import()
