"""Importer checks core format-1 release/plan claims, even with recomputed bundle pins."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from documentation.bundles import check_release, digest, load, unpack
from test_documentation import fixture, zipped


class BundleContractTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = fixture(self.root, ('0.1.4',))
        self.config_value = json.loads(self.config.read_text())
        self.original = unpack((self.root / '0.1.4.zip').read_bytes())
        self.manifest = json.loads(self.original['manifest.json'])

    def write(self, mutate, *, entry_mutation=None):
        manifest = deepcopy(self.manifest)
        mutate(manifest)
        raw = zipped(self.original | {'manifest.json': json.dumps(manifest).encode()})
        (self.root / '0.1.4.zip').write_bytes(raw)
        config = deepcopy(self.config_value)
        config['editions'][0]['sha256'] = digest(raw)
        if entry_mutation: entry_mutation(config['editions'][0])
        self.config.write_text(json.dumps(config))

    def test_arbitrary_profile_is_rejected_even_when_topic_and_release_agree(self):
        def mutate(manifest):
            manifest['release']['profiles'] = ['experimental']
            for topic in manifest['plan']['topics']: topic['profile'] = 'experimental'
            manifest['plan']['topics'][1]['id'] = 'other'
        self.write(mutate)
        with self.assertRaises(ValueError): load(self.config)

    def test_complete_release_identity_and_profile_history_are_required(self):
        mutations = [lambda m: m['release'].pop('coordinates'),
                     lambda m: m['release']['coordinates'].update(version='0.1.5'),
                     lambda m: m['release'].update(documentation={'status': 'complete'}),
                     lambda m: m['release'].update(status='published'),
                     lambda m: m['release'].update(profiles=['embedded']),
                     lambda m: m['release']['artifacts'].pop('zooglass-0.1.4.jar'),
                     lambda m: m['release']['artifacts']['zooglass-0.1.4.jar'].update(sha256='invalid'),
                     lambda m: m['release']['artifacts']['zooglass-0.1.4.jar'].update(path='../service.jar'),
                     lambda m: m['release']['evidence'].pop('combined.json')]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                self.write(mutate)
                with self.assertRaises(ValueError): load(self.config)

    def test_plan_schema_revision_provenance_topics_and_assets_are_checked(self):
        mutations = [lambda m: m['plan'].update(format=True),
                     lambda m: m['plan'].update(extra=True),
                     lambda m: m['plan'].update(retrospective='yes'),
                     lambda m: m['plan'].update(documentationRevision=True),
                     lambda m: m['plan'].update(documentationRevision=0),
                     lambda m: m['plan'].update(guideSourceCommit='main'),
                     lambda m: m['plan'].update(guideSourceCommit='b' * 40),
                     lambda m: m['plan'].update(assets=['service/intro.md']),
                     lambda m: m['plan'].update(assets=['extra.txt', 'extra.txt']),
                     lambda m: m['plan']['topics'][0].update(title='bad\nheading'),
                     lambda m: m['plan']['topics'][0].update(title=''),
                     lambda m: m['plan']['topics'][0].update(extra=True),
                     lambda m: m['plan']['topics'][0].update(source='intro.html')]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                self.write(mutate)
                with self.assertRaises(ValueError): load(self.config)
        self.write(lambda m: m['plan'].update(guideSourceCommit='b' * 40, retrospective=True))
        editions, _ = load(self.config)
        self.assertTrue(editions[0].manifest['plan']['retrospective'])

    def test_profile_era_boundaries_cannot_be_relabelled_consistently(self):
        candidate = json.loads(json.dumps(self.manifest['release']).replace('0.1.4', '0.1.3'))
        with self.assertRaisesRegex(ValueError, 'Combined candidates'):
            check_release(candidate)
        directory = self.root / 'historical'; directory.mkdir()
        fixture(directory, ('0.1.3',))
        raw = unpack((directory / '0.1.3.zip').read_bytes())
        historical = json.loads(raw['manifest.json'])['release']
        check_release(historical)
        relabelled = json.loads(json.dumps(historical).replace('0.1.3', '0.1.4'))
        with self.assertRaisesRegex(ValueError, 'Historical releases'):
            check_release(relabelled)

    def test_source_commit_must_be_valid_even_when_external_pin_agrees(self):
        self.write(lambda m: (m['release'].update(sourceCommit='main'),
                              m['plan'].update(guideSourceCommit='main')),
                   entry_mutation=lambda entry: entry.update(sourceCommit='main'))
        with self.assertRaises(ValueError): load(self.config)

    def test_preview_config_and_reference_inventory_are_strict(self):
        for mutate in (lambda c: c.update(format=True), lambda c: c.update(editions={}),
                       lambda c: c['editions'][0].update(sourceReferences='not-a-list'),
                       lambda c: c['editions'][0].update(sourceReferences=['x.md', 'x.md'])):
            with self.subTest(mutation=mutate):
                changed = deepcopy(self.config_value); mutate(changed)
                self.config.write_text(json.dumps(changed))
                with self.assertRaises(ValueError): load(self.config)


if __name__ == '__main__': unittest.main()
