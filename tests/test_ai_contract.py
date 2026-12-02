"""Characterize existing API payloads using an HTTP boundary mock."""
import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from smart_autophase.advisor import analysis as advisor
from smart_autophase.advisor import ai


class AIContractTests(unittest.TestCase):
    def test_network_http_and_bad_response_have_stable_codes(self):
        from smart_autophase.core.errors import AppError
        for error, code in ((urllib.error.URLError('offline'), 'API_NETWORK'),
                            (TimeoutError('timeout'), 'API_NETWORK'),
                            (urllib.error.HTTPError('https://example.invalid',401,'denied',{},None),'API_FAILURE')):
            with self.subTest(code=code),patch('smart_autophase.advisor.ai.urllib.request.urlopen',side_effect=error):
                with self.assertRaises(AppError) as raised:
                    ai.analyze_system({},[],'test-key','test-model')
                self.assertEqual(raised.exception.code,code)
        with patch('smart_autophase.advisor.ai.urllib.request.urlopen',return_value=io.BytesIO(b'{"choices":[]}')):
            with self.assertRaises(AppError) as raised:
                ai.analyze_system({},[],'test-key','test-model')
        self.assertEqual(raised.exception.code,'API_FAILURE')

    def test_english_ui_requests_an_english_answer(self):
        response=io.BytesIO(b'{"choices":[{"message":{"content":"review"}}]}')
        with patch('smart_autophase.advisor.ai.urllib.request.urlopen',return_value=response) as send:
            ai.analyze_system({},[],'test-key','test-model',language='en')
        payload=json.loads(send.call_args.args[0].data)
        self.assertIn('Reply in English.',payload['messages'][0]['content'])

    def test_system_request_contains_report_points_and_bearer_header(self):
        trace = advisor.synthetic_case('Full + Sub / aligned')[0]
        report = advisor.system_report([trace], 20, 16000, 0, 'Outdoor / open air')
        points = [advisor.api_points(trace, 20, 16000)]
        response = io.BytesIO(b'{"choices":[{"message":{"content":"review"}}]}')
        with patch('smart_autophase.advisor.ai.urllib.request.urlopen', return_value=response) as send:
            result = ai.analyze_system(report, points, 'test-key', 'test-model')
        self.assertEqual(result, 'review')
        request = send.call_args.args[0]
        self.assertEqual(request.get_header('Authorization'), 'Bearer test-key')
        payload = json.loads(request.data)
        self.assertEqual(payload['model'], 'test-model')
        data = json.loads(payload['messages'][1]['content'])
        self.assertEqual(data, json.loads(json.dumps({'local_dsp_report': report, 'measurements': points})))
        self.assertNotIn('test-key', request.data.decode())

    def test_single_trace_request_and_missing_key(self):
        trace = advisor.synthetic_case('Full + Sub / aligned')[0]
        with self.assertRaisesRegex(ValueError, 'API key'):
            ai.analyze(trace, [], '', 'test', 0, 20, 16000)
        response = io.BytesIO(b'{"choices":[{"message":{"content":"review"}}]}')
        with patch('smart_autophase.advisor.ai.urllib.request.urlopen', return_value=response) as send:
            self.assertEqual(ai.analyze(trace, [], 'test-key', 'test', 0, 20, 16000), 'review')
        payload = json.loads(json.loads(send.call_args.args[0].data)['messages'][1]['content'])
        self.assertEqual(len(payload['points']), 180)
        self.assertEqual(payload['name'], trace.name)
