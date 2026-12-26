"""A preview cannot replace a deployed site or alter its activation."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from deployment import digest, encoded, inventory
from verify_frozen import check_source, compare


class FrozenTests(unittest.TestCase):
    def setUp(self):
        self.site = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.control = {'sourceCommit': 'a' * 40, 'catalogueSha256': 'b' * 64}
        self.docs = {'catalogueSha256': 'b' * 64, 'editions': {'0.1.4': {}}}
        (self.site / 'index.html').write_text('released')
        self.control['siteManifestSha256'] = self.write(self.docs)

    def write(self, docs):
        path = self.site / 'site-deployment.json'
        path.unlink(missing_ok=True)
        (self.site / 'documentation-deployment.json').write_bytes(encoded(docs))
        path.write_bytes(encoded({'format': 1, 'stage': 'latest', 'latestComplete': '0.1.4',
                                  'activationSha256': 'c' * 64, 'rendererCommit': 'd' * 40,
                                  'baseUrl': 'https://zooglass.io/', 'files': inventory(self.site)}))
        return digest(path.read_bytes())

    def test_only_temporary_catalogue_hash_can_vary(self):
        self.write(self.docs | {'catalogueSha256': 'e' * 64})
        before = inventory(self.site)
        compare(self.site, self.control)
        self.assertEqual(before, inventory(self.site))
        self.write(self.docs | {'editions': {}})
        with self.assertRaisesRegex(ValueError, 'differs from production'):
            compare(self.site, self.control)
        (self.site / 'index.html').write_text('preview')
        self.write(self.docs)
        with self.assertRaisesRegex(ValueError, 'differs from production'):
            compare(self.site, self.control)

    def test_changed_activation_or_product_inputs_block_the_freeze(self):
        with patch('verify_frozen.git', side_effect=['', 'documentation-production.json']) as git:
            with self.assertRaisesRegex(ValueError, 'Production inputs changed'):
                check_source(self.control)
            for item in ('documentation-production.json', 'documentation/releases', 'src'):
                self.assertIn(item, git.call_args.args)
