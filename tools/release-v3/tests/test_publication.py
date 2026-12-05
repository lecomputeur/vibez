import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
os.environ.setdefault('VIBEZ_RELEASE_VERSION', json.loads((ROOT / 'desktop/package.json').read_text())['version'])
spec = importlib.util.spec_from_file_location('verify_assets', ROOT / 'tools/release-v3/verify-published-assets.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in verify.REQUIRED:
            (self.root / name).write_bytes(b'test artifact' * 100)
        (self.root / 'source-commit.txt').write_text(verify.SOURCE + '\n')
        entries = sorted(verify.REQUIRED | {'source-commit.txt'})
        self.manifest = ''.join(hashlib.sha256((self.root / name).read_bytes()).hexdigest() + '  ' + name + '\n' for name in entries)
        (self.root / 'SHA256SUMS').write_text(self.manifest)
    def check(self):
        with contextlib.redirect_stdout(io.StringIO()):
            verify.verify(self.root)
    def test_exact_complete_set_passes(self):
        self.check()
    def test_modified_installer_fails(self):
        (self.root / sorted(verify.REQUIRED)[0]).write_bytes(b'changed' * 200)
        with self.assertRaises(ValueError): self.check()
    def test_missing_platform_fails(self):
        (self.root / sorted(verify.REQUIRED)[0]).unlink()
        with self.assertRaises(ValueError): self.check()
    def test_wrong_source_fails(self):
        (self.root / 'source-commit.txt').write_text('0' * 40)
        with self.assertRaises(ValueError): self.check()
    def test_duplicate_manifest_fails(self):
        (self.root / 'SHA256SUMS').write_text(self.manifest + self.manifest.splitlines()[0] + '\n')
        with self.assertRaises(ValueError): self.check()
    def test_path_traversal_fails(self):
        (self.root / 'SHA256SUMS').write_text('0' * 64 + '  ../outside\n')
        with self.assertRaises(ValueError): self.check()
    def test_public_pages_point_to_linux_and_old_platform_urls_redirect(self):
        for name in ('index.html', 'linux.html', 'contribute.html', 'code-signing-policy.html'):
            page = (ROOT / 'docs' / name).read_text()
            self.assertIn('Linux', page)
            self.assertNotRegex(page, r'(?i)\b(windows|macos|microsoft store)\b')
        for name in ('windows.html', 'macos.html'):
            page = (ROOT / 'docs' / name).read_text()
            self.assertIn('content="noindex,follow"', page)
            self.assertIn('http-equiv="refresh" content="0; url=./"', page)
            self.assertIn('href="./"', page)
            self.assertNotIn('/releases/download/', page)

    def test_public_download_guide_has_all_five_current_linux_packages(self):
        readme = (ROOT / 'README.md').read_text()
        self.assertIn('https://lecomputeur.github.io/vibez/linux.html#v4-alpha', readme)
        self.assertNotRegex(readme, r'(?i)\b(windows|macos|microsoft store)\b')
        release = re.search(r'/releases/tag/v(4\.\d+\.\d+(?:-(?:alpha|beta)\.\d+)?)\b', readme)
        self.assertIsNotNone(release)
        version = release.group(1)
        prefix = f'https://github.com/lecomputeur/vibez/releases/download/v{version}/'
        linux = (ROOT / 'docs/linux.html').read_text()
        actual = set(re.findall(r'href="' + re.escape(prefix) + r'([^"]+)"', linux))
        formats = ('deb', 'rpm', 'flatpak', 'AppImage', 'pkg.tar.zst')
        self.assertEqual(actual, {f'VibeZ-{version}-Linux-x64.{ext}' for ext in formats})

if __name__ == '__main__':
    unittest.main()
