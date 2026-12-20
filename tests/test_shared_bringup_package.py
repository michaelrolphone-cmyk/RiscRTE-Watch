"""Read-only package admission and release-control regressions."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PUBLISHER = ROOT / 'scripts/publish_shared_bringup.py'
HEAD = 'a' * 40
REPOSITORY = 'michaelrolphone-cmyk/RiscRTE-Watch'
BRANCH = 'refs/heads/work/shared-bringup-20261102'


class BringupPackage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cwd = Path(temp.name)
        self.closure = self.cwd / 'closure'
        self.assets = self.cwd / 'release-assets'
        self.env = {
            'GITHUB_REPOSITORY': REPOSITORY,
            'BRINGUP_HEAD': HEAD,
            'GITHUB_SHA': HEAD,
            'GITHUB_REF': BRANCH,
            'GITHUB_EVENT_NAME': 'pull_request',
        }

        def write(name, data):
            path = self.closure / name
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(data).encode() if isinstance(data, dict) else data
            path.write_bytes(payload)
            return hashlib.sha256(payload).hexdigest()

        elf = write('application/bringup.elf', b'example-elf')
        manifest = write('application/bringup.json', b'{}')
        write('application/SOURCE-NOTICE.txt', b'notice')
        write('application/build.json', {
            'sha256': elf, 'bytes': len(b'example-elf'), 'source_revision': HEAD,
            'manifest_sha256': manifest,
        })
        for repo in ('Watch', 'System', 'Runtime', 'X4Runtime', 'WatchProduct',
                     'WaveProduct', 'X4Product', 'Bootfs'):
            write(f'source/{repo}.head', HEAD.encode())
            write(f'source/{repo}.tar.gz', repo.encode())
        baseline = 'home-shared-83afd19e5184eb511cc205299c83eb9cb5c05430'
        write('baseline/baseline.json', {'tag': baseline})
        write('qualification/shared/normal.log', b'ok')
        packages = {}
        admissions = {}
        for lane in ('watch', 'wave', 'x4'):
            packages[lane] = {
                'store_roundtrip': True, 'sd_roundtrip': True,
                'unrelated_canonical_bytes_preserved': True,
                'unrelated_sd_bytes_preserved': True,
                'shared_elf_sha256': elf,
                'store_sha256': write(f'assembly/{lane}/store.bin', b'store'),
                'sd_archive_sha256': write(f'assembly/{lane}/sd-apps.zip', b'sd'),
            }
            admissions[lane] = {'results': [{'result': {
                'prepared': True, 'cohort_validated': True, 'sd_elf_validated': True,
                'storage_calls': 0, 'hardware_calls': 0,
            }}]}
        assembly = write('assembly/assembly.json', {
            'products': packages, 'packed': True, 'usb_candidate_included': False,
            'baseline_tag': baseline,
            'shared_elf_sha256': elf,
        })
        for mode in ('normal', 'sanitized'):
            write(f'admission/{mode}/receipt.json', {
                'sanitized': mode == 'sanitized',
                'products': admissions,
                'product_binding': {'bringup_source_commit': HEAD, 'assembly_sha256': assembly},
            })

    def invoke_offline(self, option='--validate-only'):
        previous = Path.cwd()
        with patch.dict(os.environ, self.env, clear=True), \
                patch.object(sys, 'argv', [str(PUBLISHER), option]), \
                patch('urllib.request.urlopen', side_effect=AssertionError('network request')) as network:
            try:
                os.chdir(self.cwd)
                runpy.run_path(str(PUBLISHER), run_name='__main__')
            finally:
                os.chdir(previous)
                network.assert_not_called()

    def validate(self):
        with self.assertRaises(SystemExit) as exit_status:
            self.invoke_offline()
        self.assertEqual(exit_status.exception.code, 0)
        return (self.assets / 'release-manifest.json').read_bytes()

    def test_pr_verifies_the_whole_package_without_credentials(self):
        manifest = self.validate()
        record = json.loads(manifest)
        self.assertEqual(record['source'], HEAD)
        self.assertEqual(len(record['assets']), 30)
        for asset in record['assets']:
            data = (self.assets / asset['name']).read_bytes()
            self.assertEqual(asset['size'], len(data))
            self.assertEqual(asset['sha256'], hashlib.sha256(data).hexdigest())
        shutil.rmtree(self.assets)
        self.assertEqual(manifest, self.validate())
        self.assertFalse((self.cwd / 'publication.json').exists())

    def test_modified_product_is_rejected(self):
        (self.closure / 'assembly/wave/store.bin').write_bytes(b'changed')
        with self.assertRaises(AssertionError):
            self.invoke_offline()

    def test_changed_release_metadata_is_rejected(self):
        for name in ('application/bringup.json', 'assembly/assembly.json'):
            path = self.closure / name
            original = path.read_bytes()
            with self.subTest(name=name):
                path.write_bytes(original+b' ')
                with self.assertRaises(AssertionError):
                    self.invoke_offline()
                shutil.rmtree(self.assets)
                path.write_bytes(original)

    def test_missing_sanitized_admission_is_rejected(self):
        receipt = self.closure / 'admission/sanitized/receipt.json'
        data = json.loads(receipt.read_text())
        data['products']['x4']['results'].clear()
        receipt.write_text(json.dumps(data))
        with self.assertRaises(AssertionError):
            self.invoke_offline()

    def test_publication_rejects_wrong_event_branch_head_or_missing_consent(self):
        self.env['BRINGUP_PUBLISH'] = 'true'
        for event, ref, head, opt_in in [
            ('pull_request', BRANCH, HEAD, 'true'),
            ('workflow_dispatch', 'refs/heads/main', HEAD, 'true'),
            ('workflow_dispatch', BRANCH, 'b'*40, 'true'),
            ('workflow_dispatch', BRANCH, HEAD, 'false'),
        ]:
            self.env.update(GITHUB_EVENT_NAME=event, GITHUB_REF=ref,
                            GITHUB_SHA=head, BRINGUP_PUBLISH=opt_in)
            with self.subTest(event=event, ref=ref, head=head, opt_in=opt_in):
                with self.assertRaisesRegex(SystemExit, 'explicit dispatch'):
                    self.invoke_offline('--publish')

    def test_publication_rejects_unverified_manifest_before_network_access(self):
        self.validate()
        (self.closure / 'package').mkdir()
        (self.closure / 'package/release-manifest.json').write_bytes(b'{}')
        shutil.rmtree(self.assets)
        self.env.update(GITHUB_EVENT_NAME='workflow_dispatch', BRINGUP_PUBLISH='true')
        with self.assertRaisesRegex(SystemExit, 'differs from read-only admission'):
            self.invoke_offline('--publish')

    def test_workflow_restricts_write_permission_to_guarded_dispatch(self):
        workflow = (ROOT / '.github/workflows/shared-bringup.yml').read_text()
        qualification, publication = workflow.split('\n  publish:\n')
        self.assertIn('default: false', qualification)
        self.assertIn('publish_shared_bringup.py --validate-only', qualification)
        self.assertNotIn('contents: write', qualification)
        self.assertNotIn('GITHUB_TOKEN:', qualification)
        self.assertIn("github.event_name == 'workflow_dispatch' && inputs.publish", publication)
        self.assertIn("github.ref == '" + BRANCH + "'", publication)
        self.assertIn('needs: [product-assembly]', publication)
        self.assertIn('publish_shared_bringup.py --publish', publication)


if __name__ == '__main__':
    unittest.main()
