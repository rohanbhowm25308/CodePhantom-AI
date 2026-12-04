"""Dependency-light checks that can run before uploading the GitHub project."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class DeploymentChecks(unittest.TestCase):
    def test_project_layout(self):
        for name in ("app.py", "render.yaml", "requirements.txt", "templates/index.html",
                     "templates/login.html", "static/login.js", "static/login.css", ".python-version"):
            self.assertTrue((ROOT / name).is_file(), name)

    def test_no_private_runtime_state_in_distributable_source(self):
        for name in (".env", ".secret_key", "codephantom.db", ".git"):
            self.assertFalse((ROOT / name).exists(), name)
        ignore = (ROOT / ".gitignore").read_text()
        for secret in (".env", ".secret_key", "*.db", "venv/"):
            self.assertIn(secret, ignore)

    def test_flask_microphone_policy_and_upload_caps(self):
        app = (ROOT / "app.py").read_text()
        self.assertIn("microphone=(self)", app)
        self.assertIn('26 * 1024 * 1024', app)
        self.assertIn('3 * 1024 * 1024', app)
        projects = (ROOT / "projects.py").read_text()
        self.assertIn('MAX_ZIP = 25_000_000', projects)
        self.assertIn('len(archive) > MAX_ZIP', projects)

    def test_local_code_runner_is_forced_off_in_production_and_render(self):
        import sandbox
        with patch.dict(os.environ, {"APP_ENV": "production", "LOCAL_RUN": "1", "RENDER": "false"}):
            self.assertFalse(sandbox._local_allowed())
        with patch.dict(os.environ, {"APP_ENV": "development", "LOCAL_RUN": "1", "RENDER": "true"}):
            self.assertFalse(sandbox._local_allowed())

    def test_render_settings(self):
        config = (ROOT / "render.yaml").read_text()
        self.assertIn('healthCheckPath: /healthz', config)
        self.assertIn('generateValue: true', config)
        self.assertIn('app:app', config)
        self.assertEqual((ROOT / ".python-version").read_text().strip(), "3.12")
        try:
            import yaml
        except ImportError:
            return
        doc = yaml.safe_load(config)
        self.assertEqual(len(doc["services"]), 1)
        service = doc["services"][0]
        self.assertEqual(service["runtime"], "python")
        self.assertEqual(service["plan"], "free")
        self.assertIn('gunicorn', service['startCommand'])
        envs = {e['key']: e for e in service['envVars']}
        self.assertEqual(envs['APP_ENV']['value'], 'production')
        self.assertTrue(envs['SECRET_KEY']['generateValue'])

    def test_python_syntax(self):
        for py in ROOT.glob('*.py'):
            with self.subTest(file=py.name):
                compile(py.read_bytes(), str(py), 'exec')

    @unittest.skipUnless(__import__('shutil').which('node'), 'Node.js unavailable')
    def test_javascript_syntax(self):
        for js in (ROOT / 'static').glob('*.js'):
            with self.subTest(file=js.name):
                completed = subprocess.run(['node', '--check', str(js)], capture_output=True, text=True)
                self.assertEqual(completed.returncode, 0, completed.stderr)


if __name__ == '__main__':
    unittest.main()
