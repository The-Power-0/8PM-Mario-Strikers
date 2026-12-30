"""Game-free portable-install regression tests.
Run from the repository with Python 3: python -m unittest discover -s tests -p test_portable_install.py
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).absolute().parents[1]
sys.path[:0] = [str(ROOT/'installer'), str(ROOT/'tools/release')]
import common
import game_files
import portable_check
import update


class PortableInstall(unittest.TestCase):
    def test_copy_is_independent_after_source_change_and_folder_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'source.bin'
            source.write_bytes(b'local synthetic test data')
            install = root/'installation'
            dest = install/'build/dump/update/fixture.bin'
            game_files.place(source, dest)
            source.write_bytes(b'modified source')
            moved = root/'moved installation'
            install.rename(moved)
            self.assertEqual((moved/'build/dump/update/fixture.bin').read_bytes(),
                             b'local synthetic test data')

    def test_containment_keeps_lexical_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            candidate = root/'build'/'nested'/'file'
            self.assertEqual(common.within(root, candidate), candidate.absolute())
            with self.assertRaises(ValueError):
                common.within(root, root/'..'/'outside')
            with self.assertRaises(ValueError):
                common.within(root, root)

    def test_readonly_inputs_reject_protected_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'install'
            out = root/'build'/'sample'
            out.mkdir(parents=True)
            with self.assertRaises(ValueError):
                game_files.readonly((out,), root)
            with self.assertRaises(ValueError):
                game_files.readonly((root.parent,), root)
            source = root.parent/'external'
            source.mkdir()
            game_files.readonly((source,), root)

    def test_relocated_bundled_dependency_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'install'
            for name in portable_check.REQUIRED:
                path = root/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'fixture')
            cache = root/'installer/cache'
            cache.mkdir(parents=True)
            entry = {'url': 'https://example.invalid/python.zip',
                     'sha256': hashlib.sha256(b'fixture').hexdigest()}
            (cache/'python.zip').write_bytes(b'fixture')
            (root/'installer/toolchain.lock.json').write_text(json.dumps({'python':entry,'wheels':[]}))
            portable_check.check(root)
            moved = root.with_name('new install')
            root.rename(moved)
            portable_check.check(moved)
            (moved/'installer/cache/python.zip').write_bytes(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'damaged offline dependency'):
                portable_check.check(moved)

    def test_upstream_group_service_is_not_an_update_channel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'strikers.ini').write_text('group_service = https://upstream.invalid\nupdate_service =\n')
            with patch.object(update, 'ROOT', root), patch.dict(os.environ, {'STRIKERS_UPDATE_BASE': ''}):
                with self.assertRaisesRegex(ValueError, 'No update service'):
                    update.service()

    def test_archive_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root/'bad.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('../outside.txt', 'fixture')
            with self.assertRaises(ValueError):
                common.safe_unzip(archive, root/'destination')
            self.assertFalse((root/'outside.txt').exists())


if __name__ == '__main__':
    unittest.main()
