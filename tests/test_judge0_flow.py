"""Offline checks for hosted code execution; no Judge0 subscription required."""
import base64
import importlib.util
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parents[1] / 'sandbox.py'
spec = importlib.util.spec_from_file_location('cp_sandbox_under_test', HERE)
sandbox = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sandbox)


def response(status, payload):
    x = Mock()
    x.ok = 200 <= status < 300
    x.status_code = status
    x.json.return_value = payload
    return x


class Judge0Tests(TestCase):
    def test_unconfigured_endpoint_is_not_offered(self):
        with patch.dict(os.environ, {'JUDGE0_URL':'https://judge0-extra-ce.p.rapidapi.com', 'JUDGE0_RAPIDAPI_KEY':''}):
            self.assertFalse(sandbox._judge0_ready())

    def test_provider_credentials(self):
        with patch.dict(os.environ, {'JUDGE0_URL':'https://judge0-extra-ce.p.rapidapi.com',
                                      'JUDGE0_RAPIDAPI_KEY':'test-key',
                                      'JUDGE0_RAPIDAPI_HOST':'judge0-extra-ce.p.rapidapi.com'}):
            self.assertTrue(sandbox._judge0_ready())
            h = sandbox._judge0_headers()
            self.assertEqual(h['X-RapidAPI-Key'], 'test-key')
            self.assertEqual(h['X-RapidAPI-Host'], 'judge0-extra-ce.p.rapidapi.com')

    def test_sixteen_languages_advertised_for_configured_provider(self):
        with patch.dict(os.environ, {'JUDGE0_URL':'https://judge0-extra-ce.p.rapidapi.com', 'JUDGE0_RAPIDAPI_KEY':'test-key'}):
            self.assertEqual(len(sandbox.languages()), 16)
            self.assertEqual(sandbox.backend(), 'judge0')

    def test_async_submit_then_poll_success(self):
        payload = {'stdout':base64.b64encode(b'30\n').decode(), 'stderr':None,
                   'status':{'id':3}, 'exit_code':0, 'time':'0.04', 'memory':8000}
        with patch.dict(os.environ, {'JUDGE0_URL':'https://judge0-extra-ce.p.rapidapi.com', 'JUDGE0_RAPIDAPI_KEY':'test-key'}):
            with patch.object(sandbox.requests, 'post', return_value=response(201, {'token':'test-token'})) as post:
                with patch.object(sandbox.requests, 'get', return_value=response(200, payload)) as get:
                    with patch.object(sandbox.time, 'sleep'):
                        result = sandbox._run_judge0('c++', '#include <iostream>\nint main(){std::cout<<30<<"\\n";}', '')
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['stdout'], '30\n')
        self.assertEqual(result['time_ms'], 40)
        self.assertEqual(post.call_args.kwargs['params']['wait'], 'false')
        self.assertEqual(post.call_args.kwargs['json']['language_id'], sandbox.JUDGE0_IDS['c++'])
        self.assertEqual(get.call_args.kwargs['params']['base64_encoded'], 'true')

    def test_compile_error(self):
        payload = {'stdout':None, 'stderr':None,
                   'compile_output':base64.b64encode(b'compile failed').decode(), 'status':{'id':6}}
        with patch.dict(os.environ, {'JUDGE0_URL':'https://judge0-extra-ce.p.rapidapi.com', 'JUDGE0_RAPIDAPI_KEY':'test-key'}):
            with patch.object(sandbox.requests, 'post', return_value=response(201, {'token':'err'})):
                with patch.object(sandbox.requests, 'get', return_value=response(200, payload)):
                    with patch.object(sandbox.time, 'sleep'):
                        result = sandbox._run_judge0('java', 'not real code', '')
        self.assertEqual(result['status'], 'compile_error')
        self.assertEqual(result['stderr'], 'compile failed')

    def test_provider_rate_limit(self):
        with patch.dict(os.environ, {'JUDGE0_URL':'https://judge0-extra-ce.p.rapidapi.com', 'JUDGE0_RAPIDAPI_KEY':'test-key'}):
            with patch.object(sandbox.requests, 'post', return_value=response(429, {'message':'limit reached'})):
                with self.assertRaisesRegex(sandbox.SandboxError, 'rate limit'):
                    sandbox._run_judge0('python', 'print(1)', '')

    def test_provider_auth_error(self):
        with patch.dict(os.environ, {'JUDGE0_URL':'https://judge0-extra-ce.p.rapidapi.com', 'JUDGE0_RAPIDAPI_KEY':'test-key'}):
            with patch.object(sandbox.requests, 'post', return_value=response(401, {'message':'Unauthorized'})):
                with self.assertRaisesRegex(sandbox.SandboxError, 'authentication failed'):
                    sandbox._run_judge0('python', 'print(1)', '')

    def test_python_trace_runner_can_use_judge0(self):
        self.assertIn('python', sandbox.JUDGE0_IDS)


if __name__ == '__main__':
    import unittest
    unittest.main()
