"""Content-free synthetic checks of the P12 admission and sealing contract."""

from copy import deepcopy
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import p12_data_admit as cli


def digest(name):
    return sha256(str(name).encode()).hexdigest()


class Admission(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.base / 'custody'
        self.state.mkdir(mode=0o700)
        self.intake = self.base / 'incoming'
        self.intake.mkdir(mode=0o700)
        self.refs = self.base / 'exposure.jsonl'
        mask = os.umask(0o077)
        self.addCleanup(os.umask, mask)
        # Shrink the pinned exposure roster only in the test process.
        self.historical = {key: (value[0], 1) for key, value in cli.HISTORICAL.items()}
        self.enterContext(patch.object(cli, 'HISTORICAL', self.historical))
        self.ns = digest('reviewed namespace')
        self.write_references()

    def test_preflight_checks_presence_without_validating_or_admitting(self):
        argv = ['p12_data_admit.py', '--preflight', '--task', 'g03-holdout', '--intake', str(self.intake),
                '--references', str(self.refs), '--state', str(self.state)]
        missing = io.StringIO()
        with patch('sys.argv', argv), redirect_stdout(missing):
            self.assertEqual(cli.main(), 2)
        report = json.loads(missing.getvalue())
        self.assertEqual(report['missing'], ['ciphertext', 'manifest', 'projection'])
        for name in ('manifest.json', 'projection.jsonl', 'corpus.age'):
            self.write(self.intake / name, b'not parsed by preflight')
        present = io.StringIO()
        with patch('sys.argv', argv), redirect_stdout(present):
            self.assertEqual(cli.main(), 0)
        self.assertEqual(json.loads(present.getvalue())['status'], 'INPUT_PRESENT_UNVALIDATED')
        self.assertFalse((self.state / 'g03-holdout').exists())

    def write(self, path, data):
        path.write_bytes(data)
        return cli.sha(path)

    def write_jsonl(self, path, rows):
        return self.write(path, ''.join(json.dumps(row) + '\n' for row in rows).encode())

    def f(self, marker):
        return {key: digest((marker, key)) for key in cli.HASH_AXES} | {
            'near_bands': [digest((marker, 'band', i)) for i in range(4)],
            'namespace': self.ns,
        }

    def write_references(self, omit=None, collide=None):
        rows = []
        for key, (pin, _) in self.historical.items():
            if key == omit:
                continue
            row = self.f(key) | {'panel': key, 'artifact_sha256': pin, 'ordinal': 1,
                                 'feature_vectors': {'test-abi': digest(key + '-vector')},
                                 'from': '2025-04-01T00:00:00Z', 'until': '2025-04-02T00:00:00Z'}
            if collide:
                row[collide[0]] = collide[1]
            rows.append(row)
        self.reference_sha = self.write_jsonl(self.refs, rows)

    def package(self, task, day=1, counts=None, minimum=None):
        gate, label_task, roles = cli.TASKS[task]
        holdout = task.endswith('holdout')
        counts = counts or ({'BENIGN': 1000, 'POSITIVE': 500} if holdout else {'BENIGN': 4, 'POSITIVE': 4})
        self.rows = []
        for j, role in enumerate(sorted(roles)):
            for label, n in counts.items():
                for i in range(n):
                    identity = (task, role, label, i)
                    f = self.f(identity)
                    self.rows.append({
                        'lineage': {
                            'schema_version': 'evaluation-lineage-2', 'sample_id': digest((identity, 'sample')),
                            'source_artifact_sha256': digest(task), 'gate': gate, 'unit': 'REQUEST',
                            'unit_id': digest((identity, 'unit')), 'task': label_task,
                            'feature_abi': 'test-abi' if gate == 'G06' else None,
                            'source_label': 'UNLABELLED', 'research_label': label,
                            'label_basis': 'INDEPENDENT_ADJUDICATION', 'permission_ref': digest('right'),
                            'adjudication_ref': digest((identity, 'adjudication')),
                            'reviewer_refs': [digest('reviewer 1'), digest('reviewer 2')], 'independent_review': True,
                            'role': role, 'source_kind': 'INDEPENDENT_APPROVED',
                            'collection_window': {'from': f'2026-01-{day+j:02}T00:00:00Z',
                                                  'until': f'2026-01-{day+j+1:02}T00:00:00Z'},
                            'fingerprints': {k: v for k,v in f.items() if k != 'canonical'} |
                                            {'vector': digest((identity, 'vector')) if gate == 'G06' else None},
                            'in_scope': 'IN_SCOPE', 'observable_at': 'AT_DISPATCH',
                            'admission_reason': 'INDEPENDENT_APPROVAL',
                        },
                        'canonical': f['canonical'], 'observation': 'SIGNED' if i % 2 else 'DIRECT',
                        'methods': [sorted(cli.METHODS)[i%4]], 'utf8': 'VIETNAMESE_UTF8' if i % 2 == 0 else 'ABSENT',
                        'http_fields': {'uri': 'AVAILABLE', 'headers': 'AVAILABLE', 'body': 'AVAILABLE'},
                        'label_origin': 'INDEPENDENT_ADJUDICATION',
                    })
        # A framing-only fixture with no plaintext data or encryption claim.
        envelope = self.write(self.intake / 'corpus.age', cli.AGE_MAGIC + bytes(96))
        self.manifest = {
            'schema_version': 'p12-intake-manifest-1', 'task': task,
            'rights': {'authorized_task': task, 'authority_ref': digest('right'), 'license_ref': digest('license'),
                       'retention_until': (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
                       'redistribution': 'RESTRICTED'},
            'approval_refs': {k: digest(k) for k in ('owner', 'custodian', 'label_review', 'source_privacy_review',
                                                   'scope_review', 'fingerprint_method_review', 'exposure_review',
                                                   'recipient_custody')},
            'artifact': {'encrypted_sha256': envelope, 'source_sha256': digest(task),
                         'source_version_ref': digest('version'), 'source_provenance_ref': digest('provenance'),
                         'format': 'AGE_V1', 'dataset_kind': 'APPROVED_FULL_HTTP' if gate == 'G03'
                         else 'APPROVED_NATIVE_DISPATCH'},
            'namespace': self.ns, 'evaluation_unit': 'REQUEST',
            'exposure': 'UNEXPOSED_AND_ESCROWED_TO_P14' if holdout else 'DEVELOPMENT_ONLY',
            'minimum_effective': {role: minimum or (counts if holdout else {'BENIGN': 1, 'POSITIVE': 1})
                                  for role in roles},
        }

    def run_admit(self, task):
        self.manifest['projection_sha256'] = self.write_jsonl(self.intake / 'projection.jsonl', self.rows)
        self.manifest['references_sha256'] = self.reference_sha
        receipt = self.write(self.intake / 'manifest.json', json.dumps(self.manifest).encode())
        return cli.admit(task, self.intake, self.refs, self.state, receipt)

    def test_rule_dev(self):
        self.package('rule-dev')
        self.assertEqual(self.run_admit('rule-dev')['status'], 'DEVELOPMENT_ADMITTED')

    def test_ai_dev_roles(self):
        self.package('ai-dev')
        self.assertEqual(self.run_admit('ai-dev')['status'], 'DEVELOPMENT_ADMITTED')

    def test_holdouts_are_task_specific_and_file_is_private(self):
        for task, day in (('g03-holdout', 1), ('g06-holdout', 11)):
            with self.subTest(task=task):
                self.package(task, day=day)
                result = self.run_admit(task)
                self.assertEqual(result['status'], 'SEALED_UNTIL_P14')
                self.assertEqual(result['holdout_evaluation_runs'], 0)
                self.assertEqual((self.state/task/'corpus.age').stat().st_mode & 0o777, 0o600)
        self.assertEqual(result['admitted_peer_checks'], ['g03-holdout'])

    def test_wrong_task_right_blocked(self):
        self.package('rule-dev')
        self.manifest['rights']['authorized_task'] = 'ai-dev'
        with self.assertRaisesRegex(cli.Rejected, 'TASK_RIGHT_MISMATCH'):
            self.run_admit('rule-dev')

    def test_canonical_and_template_leakage(self):
        for axis in ('canonical', 'template'):
            with self.subTest(axis=axis):
                self.package('ai-dev')
                self.write_references(collide=(axis, cli.projection(self.rows[0])[axis]))
                with self.assertRaisesRegex(cli.Rejected, 'HISTORICAL_EXPOSURE_LEAKAGE'):
                    self.run_admit('ai-dev')

    def test_kish_rejects_inflated_count(self):
        self.package('rule-dev', minimum={'BENIGN': 4, 'POSITIVE': 1})
        group = digest('single shared group')
        for row in self.rows[:4]:
            row['lineage']['fingerprints']['capture_group'] = group
        with self.assertRaisesRegex(cli.Rejected, 'INSUFFICIENT_KISH_SUPPORT'):
            self.run_admit('rule-dev')

    def test_privacy_and_detector_label_blocked(self):
        self.package('rule-dev')
        for bad in ({'cookie': 'DUMMY'}, {'note': 'test@example.invalid'}, {'detector_output': 'ALERT'}):
            old = deepcopy(self.rows[0])
            self.rows[0].update(bad)
            with self.assertRaisesRegex(cli.Rejected, 'PRIVACY_REJECTED'):
                self.run_admit('rule-dev')
            self.rows[0] = old
        self.rows[0]['lineage']['label_basis'] = 'MACHINE_ORACLE'
        with self.assertRaisesRegex(cli.Rejected, 'ADJUDICATION_REQUIRED'):
            self.run_admit('rule-dev')

    def test_missing_reference_fails_closed(self):
        self.package('rule-dev')
        self.write_references(omit='R3_FRESH')
        with self.assertRaisesRegex(cli.Rejected, 'REQUIRED_EXPOSURE_REFERENCE_MISSING'):
            self.run_admit('rule-dev')

    def test_new_dev_compared_against_earlier_seal(self):
        self.package('g03-holdout', day=1)
        shared = self.rows[0]['canonical']
        self.run_admit('g03-holdout')
        self.package('rule-dev', day=11)
        self.rows[0]['canonical'] = shared
        with self.assertRaisesRegex(cli.Rejected, 'PEER_PACKAGE_LEAKAGE'):
            self.run_admit('rule-dev')

    def test_drift_after_manifest_and_unsafe_mode_leave_no_custody(self):
        self.package('rule-dev')
        original = self.intake / 'corpus.age'
        original.chmod(0o644)
        with self.assertRaisesRegex(cli.Rejected, 'PRIVATE_MODE_OR_OWNER_INVALID'):
            self.run_admit('rule-dev')
        original.chmod(0o600)
        original.write_bytes(original.read_bytes() + b'X')
        with self.assertRaisesRegex(cli.Rejected, 'CUSTODY_COPY_SHA256_MISMATCH'):
            self.run_admit('rule-dev')
        self.assertFalse((self.state / 'rule-dev').exists())

    def test_holdout_minimum_applies_per_gate(self):
        self.package('g03-holdout', counts={'BENIGN': 4, 'POSITIVE': 4})
        with self.assertRaisesRegex(cli.Rejected, 'HOLDOUT_MINIMUM_SUPPORT_INVALID'):
            self.run_admit('g03-holdout')
