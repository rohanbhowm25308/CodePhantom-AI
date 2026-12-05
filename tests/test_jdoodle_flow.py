"""Offline JDoodle tests. No external calls, keys, or credits used."""
import os
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sandbox


def reply(status, payload):
    r = Mock(status_code=status, ok=200 <= status < 300)
    r.json.return_value = payload
    return r


class JDoodleTests(TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            'APP_ENV': 'production', 'RENDER': 'true', 'LOCAL_RUN': '1',
            'RUN_BACKEND': 'jdoodle', 'JDOODLE_CLIENT_ID': 'mock-id',
            'JDOODLE_CLIENT_SECRET': 'mock-secret', 'JUDGE0_URL': 'https://example.invalid',
        }, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_requires_both_credentials_and_no_paid_fallback(self):
        with patch.dict(os.environ, {'JDOODLE_CLIENT_SECRET': ''}):
            self.assertIsNone(sandbox.backend())
            self.assertEqual(sandbox.languages(), [])
            self.assertFalse(sandbox._local_allowed())

    def test_all_languages_submit_with_expected_mappings(self):
        self.assertEqual(sandbox.backend(), 'jdoodle')
        self.assertEqual(set(sandbox.languages()), set(sandbox.JUDGE0_IDS))
        self.assertEqual(len(sandbox.languages()), 16)
        for lang, (remote, version) in sandbox.JDOODLE_LANGS.items():
            with self.subTest(language=lang), patch.object(sandbox.requests, 'post', return_value=reply(200, {'output':'30\n', 'statusCode':200, 'cpuTime':'0.02', 'memory':'7768'})) as post:
                r = sandbox.execute(lang, 'example code', 'input')
                self.assertEqual(r['stdout'], '30\n')
                self.assertEqual(r['status'], 'output_only')
                self.assertIsNone(r['exit_code'])
                self.assertEqual(r['time_ms'], 20)
                self.assertEqual(post.call_args.args[0], sandbox.JDOODLE_EXECUTE_URL)
                self.assertEqual(post.call_args.kwargs['json'], {
                    'clientId':'mock-id', 'clientSecret':'mock-secret', 'script':'example code', 'stdin':'input', 'language':remote, 'versionIndex':version})
                self.assertFalse(post.call_args.kwargs['allow_redirects'])
                post.assert_called_once()

    def test_explicit_success(self):
        with patch.object(sandbox.requests, 'post', return_value=reply(200, {'output':'hello', 'statusCode':200, 'exitCode':0})):
            r = sandbox.execute('python', 'print("hello")')
        self.assertEqual(r['status'], 'ok')
        self.assertEqual(r['exit_code'], 0)

    def test_explicit_failure(self):
        with patch.object(sandbox.requests, 'post', return_value=reply(200, {'output':'compiler diagnostic', 'statusCode':200, 'compilationStatus':1})):
            r = sandbox.execute('java', 'bad code')
        self.assertEqual(r['status'], 'compile_error')
        self.assertEqual(r['stderr'], 'compiler diagnostic')
        with patch.object(sandbox.requests, 'post', return_value=reply(200, {'output':'traceback', 'statusCode':200, 'isExecutionSuccess':False})):
            r = sandbox.execute('python', 'bad code')
        self.assertEqual(r['status'], 'runtime_error')

    def test_dont_claim_success_from_http_200(self):
        with patch.object(sandbox.requests, 'post', return_value=reply(200, {'output':'SyntaxError: invalid syntax', 'statusCode':200})):
            r = sandbox.execute('python', 'bad code')
        self.assertEqual(r['status'], 'output_only')
        self.assertFalse(sandbox.output_matches(r, '30'))
        self.assertFalse(sandbox.output_matches(dict(status='output_only', stdout=''), ''))
        self.assertTrue(sandbox.output_matches(dict(status='output_only', stdout='30\n'), '30'))

    def test_quota_exhaustion_and_auth_error(self):
        for status, msg in [(429,'credits'), (401,'credentials')]:
            with self.subTest(status=status), patch.object(sandbox.requests, 'post', return_value=reply(status, {'error':'mock-secret'})) as post:
                with self.assertRaisesRegex(sandbox.SandboxError, msg) as ex:
                    sandbox.execute('python', 'print(1)')
                self.assertNotIn('mock-secret', str(ex.exception))
                post.assert_called_once()
        with patch.object(sandbox.requests, 'post', return_value=reply(200, {'statusCode':429,'error':'mock-secret'})):
            with self.assertRaisesRegex(sandbox.SandboxError, 'credits'):
                sandbox.execute('python', 'print(1)')

    def test_network_and_malformed_response(self):
        with patch.object(sandbox.requests, 'post', side_effect=sandbox.requests.Timeout('mock-secret')):
            with self.assertRaisesRegex(sandbox.SandboxError,'time') as ex:
                sandbox.execute('python', 'print(1)')
            self.assertNotIn('mock-secret', str(ex.exception))
        with patch.object(sandbox.requests, 'post', return_value=reply(200, {'statusCode':200})):
            with self.assertRaisesRegex(sandbox.SandboxError,'output'):
                sandbox.execute('python', 'print(1)')

    def test_multifile_not_silently_run_locally(self):
        with patch.object(sandbox, '_run_local') as local:
            with self.assertRaisesRegex(sandbox.SandboxError,'single-file'):
                sandbox.execute_files('python', {'a.py':'import b', 'b.py':'print(1)'}, 'a.py')
            local.assert_not_called()

    def test_version_override(self):
        with patch.dict(os.environ, {'JDOODLE_VERSION_PYTHON3':'5'}), patch.object(sandbox.requests, 'post', return_value=reply(200, {'output':'1'})) as post:
            sandbox.execute('python', 'print(1)')
            self.assertEqual(post.call_args.kwargs['json']['versionIndex'],'5')

    def test_trace_output_parsing(self):
        import tracer
        # Test actual instrumented Python locally in a controlled test with our own harmless sample.
        import subprocess
        code = 'x = 10\ny = 20\nprint(x+y)'
        p = subprocess.run([sys.executable, '-c', tracer.build(code)], capture_output=True, text=True, timeout=5)
        self.assertEqual(p.returncode, 0, p.stderr)
        with patch.object(sandbox.requests, 'post', return_value=reply(200, {'output':p.stdout, 'statusCode':200})):
            r = sandbox.execute('python', tracer.build(code), max_out=700000, max_code=80000)
        out, trace = tracer.parse(r['stdout'])
        self.assertIsNotNone(trace)
        self.assertIn('30', out)
        self.assertTrue(trace['steps'])
