"""Fixture preparation and public observation contracts without hosting anything."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import deployment_qualification as q
from documentation.bundles import decode
from documentation.import_handoff import inventory


class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.base = 'https://sproates.github.io/approved-isolated-fixture/'
        self.enterContext(patch.object(q, 'git', return_value='a' * 40))

    def test_a_b_and_failed_b_keep_distinct_complete_artifacts(self):
        a = self.root / 'a'
        b = self.root / 'b'
        first = q.prepare('a', self.base, a, self.root / 'a-recovery')
        second = q.prepare('b', self.base, b, self.root / 'b-recovery')
        self.assertNotEqual(first['archiveSha256'], second['archiveSha256'])
        self.assertEqual((a / 'documentation/0.1.3/index.html').read_bytes(),
                         (b / 'documentation/0.1.3/index.html').read_bytes())
        before = inventory(a)
        with self.assertRaisesRegex(ValueError, 'Deliberate pre-deployment'):
            q.prepare('failed-b', self.base, self.root / 'failed', self.root / 'failed-recovery')
        self.assertFalse((self.root / 'failed').exists())
        self.assertEqual(inventory(a), before)

    def test_public_observation_requires_every_expected_file(self):
        site = self.root / 'a'
        q.prepare('a', self.base, site, self.root / 'recovery')
        observed = q.observe(self.base, site, self.root / 'observed.json', request=lambda name: (site / name).read_bytes())
        self.assertEqual(observed['files'], inventory(site))
        with self.assertRaisesRegex(ValueError, 'differs'):
            q.observe(self.base, site, self.root / 'bad.json', request=lambda name: b'stale response')
        self.assertFalse((self.root / 'bad.json').exists())

    def test_production_or_unrelated_origin_is_refused(self):
        for base in ('https://zooglass.io/', 'https://sproates.github.io/zooglass-website/',
                     'https://unrelated.example/fixture/', 'http://sproates.github.io/fixture/'):
            with self.subTest(base=base), self.assertRaisesRegex(ValueError, 'isolated'):
                q.prepare('a', base, self.root / 'site', self.root / 'recovery')
        self.assertFalse((self.root / 'site').exists())


if __name__ == '__main__':
    unittest.main()
