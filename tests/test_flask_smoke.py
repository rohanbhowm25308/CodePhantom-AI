"""Real Flask route smoke tests, run when the server dependencies are installed."""
import importlib.util
import io
import os
import tempfile
import unittest
from unittest.mock import patch


@unittest.skipIf(importlib.util.find_spec('flask') is None, 'Install requirements.txt to run Flask integration tests')
class FlaskSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='cp_render_smoke_')
        cls.environment = patch.dict(os.environ, {
            'DATABASE_PATH': os.path.join(cls.temporary.name, 'test.db'),
            'SECRET_KEY': 'unit-test-only-' + 'a' * 40,
            'APP_ENV': 'production',
            'TRUST_PROXY': '1',
            'LOCAL_RUN': '0',
            'RENDER': 'true',
        })
        cls.environment.start()
        from app import app
        cls.app = app
        cls.app.testing = True

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()
        cls.temporary.cleanup()

    def setUp(self):
        self.client = self.app.test_client()

    def register(self, email='qa.user@example.com'):
        response = self.client.post('/api/auth/register', json={
            'email': email, 'password': 'test-password-12345',
        }, headers={'X-Requested-With': 'codephantom'})
        self.assertEqual(response.status_code, 200, response.get_json())

    def test_public_health_and_login_and_permissions_policy(self):
        r = self.client.get('/healthz')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, b'ok')
        self.assertIn('microphone=(self)', r.headers.get('Permissions-Policy', ''))
        self.assertEqual(self.client.get('/login').status_code, 200)

    def test_authentication_gateway(self):
        self.assertEqual(self.client.get('/').status_code, 302)
        self.assertEqual(self.client.get('/api/run/status').status_code, 401)

    def test_registration_and_production_runner(self):
        self.register('signup-' + self.temporary.name.rsplit('/', 1)[-1] + '@example.com')
        self.assertEqual(self.client.get('/').status_code, 200)
        r = self.client.get('/api/run/status')
        self.assertEqual(r.status_code, 200)
        self.assertNotEqual(r.get_json().get('backend'), 'local')
        self.assertEqual(self.client.post('/api/auth/logout', headers={
            'X-Requested-With': 'codephantom'}).status_code, 200)
        self.assertEqual(self.client.get('/').status_code, 302)

    def test_old_session_is_rejected_if_database_identity_changes(self):
        self.register('epoch-' + self.temporary.name.rsplit('/', 1)[-1] + '@example.com')
        import accounts
        original = accounts._SESSION_EPOCH
        try:
            accounts._SESSION_EPOCH = 'new-database-session-epoch'
            self.assertEqual(self.client.get('/').status_code, 302)
        finally:
            accounts._SESSION_EPOCH = original

    def test_non_project_body_rejected_but_zip_request_not_rejected_by_3mb_cap(self):
        self.register('upload-' + self.temporary.name.rsplit('/', 1)[-1] + '@example.com')
        big = b'x' * (4 * 1024 * 1024)
        rejected = self.client.post('/api/transcribe', data=big, content_type='audio/webm')
        self.assertEqual(rejected.status_code, 413)
        project = self.client.post('/api/projects', data={'zip': (io.BytesIO(big), 'invalid.zip')},
                                   content_type='multipart/form-data', headers={'X-Requested-With': 'codephantom'})
        # The invalid ZIP should be rejected as a bad ZIP (400), not by the old global 3MiB limit (413).
        self.assertEqual(project.status_code, 400, project.get_json())


if __name__ == '__main__':
    unittest.main()
