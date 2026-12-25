"""Offline regression tests; all media and budget fixtures live in temporary directories."""
import base64
import contextlib
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING
import importlib.util
import io
import json
import multiprocessing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('review_gemini', Path(__file__).resolve().parents[1] / 'review_gemini.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def price(plan, input_tokens, output_and_thinking_tokens):
    card = plan['rate_card']
    value = (Decimal(input_tokens) * Decimal(card['input_usd_per_million']) +
             Decimal(output_and_thinking_tokens) * Decimal(card['output_and_thinking_usd_per_million'])) / Decimal(1_000_000)
    return value.quantize(Decimal('0.000001'), rounding=ROUND_CEILING)


def expected_reservation(plan):
    limits = plan['limits']
    return price(plan, limits['input_tokens'], limits['output_tokens'])


def contender(path, cap, plan, queue):
    try:
        m.reserve_attempt(Path(path), cap, 4, plan)
        queue.put(True)
    except m.ReviewError:
        queue.put(False)


class ReviewTest(unittest.TestCase):
    def setUp(self):
        class FixedDate(date):
            @classmethod
            def today(cls):
                return date.fromisoformat(m.RATE_DATE)

        clock = patch.object(m, 'date', FixedDate)
        clock.start()
        self.addCleanup(clock.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.video = self.root / 'clip.mp4'
        self.video.write_bytes(b'local-offline-fixture')
        self.args = m.parser().parse_args([str(self.video)])
        self.plan = None

    def prep(self):
        return m.prepare(self.args)

    def execution(self):
        self.args.execute = True
        self.args.budget_ledger = self.root / 'budget.json'
        self.args.output_dir = self.root / 'review'
        rate_card = m.rates(self.args)
        reserve = m.cost(self.args.max_input_tokens, self.args.max_output_tokens, rate_card)
        self.args.approved_cap_usd = str(reserve * 2)
        self.plan, payload, count = self.prep()
        return self.plan, payload, count

    def assert_preserved(self, response, status):
        plan = json.loads((self.args.output_dir / 'plan.json').read_text())
        report = json.loads((self.args.output_dir / 'response.json').read_text())
        self.assertEqual(report['usageMetadata'], response['usageMetadata'])
        self.assertEqual((self.args.output_dir / 'opinion.txt').read_text(), 'Exact model opinion.\n')
        attempt = json.loads(self.args.budget_ledger.read_text())['attempts'][0]
        self.assertEqual(attempt['reserved_usd'], str(expected_reservation(plan)))
        self.assertEqual(attempt['status'], status)
        return attempt

    def generated_response(self, output_tokens, thinking_tokens, finish_reason='STOP'):
        return {'candidates': [{'content': {'parts': [{'text': 'Exact model opinion.\n'}]},
                               'finishReason': finish_reason}],
                'usageMetadata': {'promptTokenCount': 100, 'candidatesTokenCount': output_tokens,
                                  'thoughtsTokenCount': thinking_tokens,
                                  'totalTokenCount': 100 + output_tokens + thinking_tokens}}

    def test_dry_run_never_uses_network_or_leaks(self):
        encoded_media = base64.b64encode(self.video.read_bytes()).decode('ascii')
        with patch.object(m, 'post', side_effect=AssertionError('NETWORK')) as post, \
                patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.main([str(self.video)]), 0)
        plan = json.loads(out.getvalue())
        self.assertEqual(plan['mode'], 'dry-run')
        self.assertNotIn('fake-secret', out.getvalue())
        self.assertNotIn(encoded_media, out.getvalue())
        self.assertFalse((self.root / 'budget.json').exists())
        post.assert_not_called()

    def test_payload_media_thinking_level_and_count(self):
        plan, payload, count = self.prep()
        part = payload['contents'][0]['parts'][1]
        self.assertEqual(part['videoMetadata'], {'fps': 4})
        self.assertEqual(part['inlineData']['mimeType'], 'video/mp4')
        self.assertEqual(part['inlineData']['data'], base64.b64encode(self.video.read_bytes()).decode('ascii'))
        self.assertEqual(count['generateContentRequest']['model'], 'models/gemini-4-neon')
        self.assertEqual(count['generateContentRequest']['contents'], payload['contents'])
        self.assertEqual(count['generateContentRequest']['systemInstruction'], payload['systemInstruction'])
        generation = payload['generationConfig']
        self.assertEqual(generation['maxOutputTokens'], m.MAX_OUTPUT_TOKENS)
        self.assertEqual(generation['thinkingConfig'], {'thinkingLevel': 'high', 'includeThoughts': False})
        self.assertNotIn('thinkingBudget', json.dumps(payload))
        self.assertNotIn('thinkingBudget', json.dumps(count))
        self.assertEqual(plan['model'], 'gemini-4-neon')
        self.assertEqual(plan['thinking_level'], 'high')
        self.assertEqual(plan['limits']['http_timeout_seconds'], m.DEFAULT_HTTP_TIMEOUT)
        self.assertEqual(plan['maximum_reserved_usd'], str(expected_reservation(plan)))
        self.assertIn('unverified', plan['compatibility']['eligibility'])
        self.assertEqual(plan['compatibility']['live_adapter_test'], 'unverified')

    def test_all_documented_thinking_levels(self):
        self.assertEqual(m.THINKING_LEVELS, ('low', 'medium', 'high', 'xhigh'))
        for level in m.THINKING_LEVELS:
            with self.subTest(level=level):
                self.args.thinking_level = level
                plan, payload, count = self.prep()
                self.assertEqual(plan['thinking_level'], level)
                self.assertEqual(payload['generationConfig']['thinkingConfig']['thinkingLevel'], level)
                self.assertEqual(count['generateContentRequest']['generationConfig']['thinkingConfig']['thinkingLevel'], level)

    def test_legacy_thinking_budget_has_migration_error(self):
        for legacy in (['--thinking-budget', '1024'], ['--thinking-budget']):
            with self.subTest(legacy=legacy), patch.object(m, 'post') as post, \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(m.main([str(self.video), *legacy]), 2)
                self.assertIn('--thinking-level', err.getvalue())
                self.assertIn('No token-budget mapping is assumed', err.getvalue())
                post.assert_not_called()

    def test_invalid_input_limits(self):
        cases = [('fps', float('nan')), ('max_input_tokens', 200001),
                 ('max_output_tokens', 0), ('max_output_tokens', m.MAX_OUTPUT_TOKENS + 1),
                 ('thinking_level', 'minimal'), ('thinking_level', 'HIGH'),
                 ('http_timeout', 0), ('http_timeout', m.MAX_HTTP_TIMEOUT + 1), ('max_calls', 5)]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                old = getattr(self.args, key)
                setattr(self.args, key, value)
                with self.assertRaises(m.ReviewError):
                    self.prep()
                setattr(self.args, key, old)

    def test_custom_output_cap_and_timeout_change_plan_and_reservation(self):
        self.args.max_output_tokens = 8192
        self.args.http_timeout = 917
        self.args.thinking_level = 'low'
        plan, payload, _ = self.prep()
        self.assertEqual(payload['generationConfig']['maxOutputTokens'], 8192)
        self.assertEqual(plan['limits']['http_timeout_seconds'], 917)
        self.assertEqual(plan['maximum_reserved_usd'], str(expected_reservation(plan)))

    def test_default_rate_card(self):
        card = m.rates(self.args)
        self.assertEqual(card['input_usd_per_million'], '3.00')
        self.assertEqual(card['output_and_thinking_usd_per_million'], '15.00')
        self.assertEqual(card['tier'], 'standard paid')
        self.assertEqual(card['source'], 'https://ai.google.dev/gemini-api/docs/pricing')
        self.assertEqual(card['as_of'], m.RATE_DATE)
        self.assertEqual(card['valid_through'], m.RATE_EXPIRY)

    def test_expiry_is_relative_to_rate_card(self):
        expiry = date.fromisoformat(m.RATE_EXPIRY)
        start = date.fromisoformat(m.RATE_DATE)
        self.assertEqual(m.rates(self.args, expiry)['valid_through'], m.RATE_EXPIRY)
        with self.assertRaises(m.ReviewError):
            m.rates(self.args, expiry + timedelta(days=1))
        with self.assertRaises(m.ReviewError):
            m.rates(self.args, start - timedelta(days=1))

    def test_explicit_dated_rate_overrides(self):
        self.args.input_usd_per_million = '4'
        self.args.output_usd_per_million = '20'
        self.args.rate_card_date = m.RATE_DATE
        self.args.rates_valid_through = m.RATE_EXPIRY
        plan, _, _ = self.prep()
        self.assertEqual(plan['rate_card']['input_usd_per_million'], '4')
        self.assertEqual(plan['rate_card']['output_and_thinking_usd_per_million'], '20')
        self.assertEqual(plan['maximum_reserved_usd'], str(expected_reservation(plan)))

    def test_partial_rates_fail(self):
        for key in ('input_usd_per_million', 'output_usd_per_million', 'rate_card_date', 'rates_valid_through'):
            with self.subTest(key=key):
                setattr(self.args, key, '2026-12-25' if 'date' in key or 'through' in key else '2')
                with self.assertRaises(m.ReviewError):
                    m.rates(self.args)
                setattr(self.args, key, None)

    def test_size_limit_accounts_for_base64(self):
        self.video.write_bytes(b'x' * 15_000_000)
        with self.assertRaisesRegex(m.ReviewError, 'JSON request'):
            self.prep()

    def test_ledger_cannot_increase_caps(self):
        plan, _, _ = self.prep()
        path = self.root / 'budget.json'
        cap = str(expected_reservation(plan) * 2)
        m.reserve_attempt(path, cap, 2, plan)
        for new_cap, calls in ((str(Decimal(cap) + 1), 2), (cap, 3)):
            with self.assertRaises(m.ReviewError):
                m.reserve_attempt(path, new_cap, calls, plan)
        self.assertEqual(len(json.loads(path.read_text())['attempts']), 1)

    def test_missing_authorization_blocks_transport(self):
        plan, payload, count = self.prep()
        with patch.object(m, 'post', side_effect=AssertionError('NETWORK')) as post:
            with self.assertRaises(m.ReviewError):
                m.execute(self.args, plan, payload, count)
        post.assert_not_called()

    def test_over_cap_count_never_generates(self):
        args = self.execution()
        with patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                patch.object(m, 'post', return_value={'totalTokens': self.args.max_input_tokens + 1}) as post:
            with self.assertRaises(m.ReviewError):
                m.execute(self.args, *args)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(post.call_args.args[0], 'countTokens')
        attempt = json.loads(self.args.budget_ledger.read_text())['attempts'][0]
        self.assertEqual(attempt['reserved_usd'], str(expected_reservation(self.plan)))
        self.assertEqual(attempt['status'], 'failed-or-ambiguous')

    def test_ambiguous_generation_keeps_reservation_without_retry(self):
        args = self.execution()
        with patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                patch.object(m, 'post', side_effect=[{'totalTokens': 100}, m.ReviewError('ambiguous')]) as post:
            with self.assertRaises(m.ReviewError):
                m.execute(self.args, *args)
        self.assertEqual(post.call_count, 2)
        self.assertEqual(json.loads(self.args.budget_ledger.read_text())['attempts'][0]['status'], 'failed-or-ambiguous')

    def test_success_preserves_opinion_usage_and_no_leaks(self):
        args = self.execution()
        opinion = 'Video 1, 00:01.25: cue arrives late.\nConfidence: medium.\n'
        response = {'candidates': [{'content': {'parts': [{'text': opinion}]}, 'finishReason': 'STOP'}],
                    'usageMetadata': {'promptTokenCount': 100, 'candidatesTokenCount': 50,
                                      'thoughtsTokenCount': 100, 'totalTokenCount': 250}}
        with patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                patch.object(m, 'post', side_effect=[{'totalTokens': 100}, response]), \
                contextlib.redirect_stdout(io.StringIO()):
            m.execute(self.args, *args)
        self.assertEqual((self.args.output_dir / 'opinion.txt').read_text(), opinion)
        self.assertEqual(json.loads((self.args.output_dir / 'response.json').read_text())['usageMetadata'], response['usageMetadata'])
        attempt = json.loads(self.args.budget_ledger.read_text())['attempts'][0]
        self.assertEqual(attempt['estimated_actual_usd'], str(price(self.plan, 100, 150)))
        saved = ''.join(path.read_text() for path in self.args.output_dir.glob('*') if path.is_file())
        saved += self.args.budget_ledger.read_text()
        self.assertNotIn('fake-secret', saved)
        self.assertNotIn(base64.b64encode(self.video.read_bytes()).decode('ascii'), saved)
        self.assertNotIn('inlineData', saved)

    def test_execute_propagates_timeout_to_both_requests(self):
        self.args.http_timeout = 917
        args = self.execution()
        response = self.generated_response(20, 10)
        with patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                patch.object(m, 'post', side_effect=[{'totalTokens': 100}, response]) as post, \
                contextlib.redirect_stdout(io.StringIO()):
            m.execute(self.args, *args)
        self.assertEqual([call.args[0] for call in post.call_args_list], ['countTokens', 'generateContent'])
        self.assertEqual([call.kwargs['timeout'] for call in post.call_args_list], [917, 917])

    def test_combined_output_boundary_is_complete(self):
        self.args.max_output_tokens = 100
        args = self.execution()
        response = self.generated_response(60, 40)
        with patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                patch.object(m, 'post', side_effect=[{'totalTokens': 100}, response]), \
                contextlib.redirect_stdout(io.StringIO()):
            m.execute(self.args, *args)
        self.assert_preserved(response, 'complete')

    def test_combined_output_overflow_preserves_evidence(self):
        self.args.max_output_tokens = 100
        args = self.execution()
        response = self.generated_response(61, 40)
        with patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                patch.object(m, 'post', side_effect=[{'totalTokens': 100}, response]):
            with self.assertRaisesRegex(m.ReviewError, 'combined response output and thinking'):
                m.execute(self.args, *args)
        self.assert_preserved(response, 'failed-or-ambiguous')

    def test_truncated_response_preserves_evidence(self):
        self.args.max_output_tokens = 100
        args = self.execution()
        response = self.generated_response(60, 40, 'MAX_TOKENS')
        with patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                patch.object(m, 'post', side_effect=[{'totalTokens': 100}, response]):
            with self.assertRaisesRegex(m.ReviewError, 'truncated'):
                m.execute(self.args, *args)
        self.assert_preserved(response, 'failed-or-ambiguous')

    def test_invalid_usage_preserves_evidence(self):
        args = self.execution()
        response = self.generated_response(20, 10)
        response['usageMetadata'] = 'invalid usage schema'
        with patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                patch.object(m, 'post', side_effect=[{'totalTokens': 100}, response]):
            with self.assertRaisesRegex(m.ReviewError, 'Invalid usage response schema'):
                m.execute(self.args, *args)
        self.assert_preserved(response, 'failed-or-ambiguous')

    def test_bad_response_schema_keeps_reservation(self):
        args = self.execution()
        with patch.dict(m.os.environ, {'GEMINI_API_KEY': 'fake-secret'}), \
                patch.object(m, 'post', side_effect=[{'totalTokens': 100}, {'candidates': [{'content': []}]}]):
            with self.assertRaises(m.ReviewError):
                m.execute(self.args, *args)
        attempt = json.loads(self.args.budget_ledger.read_text())['attempts'][0]
        self.assertEqual(attempt['reserved_usd'], str(expected_reservation(self.plan)))
        self.assertEqual(attempt['status'], 'failed-or-ambiguous')

    def test_concurrent_reservations_obey_shared_cap(self):
        plan, _, _ = self.prep()
        cap = str(expected_reservation(plan) * 2)
        ctx = multiprocessing.get_context('fork')
        queue = ctx.Queue()
        path = self.root / 'shared.json'
        workers = [ctx.Process(target=contender, args=(str(path), cap, plan, queue)) for _ in range(8)]
        for process in workers:
            process.start()
        for process in workers:
            process.join(10)
            self.assertEqual(process.exitcode, 0)
        outcomes = [queue.get(timeout=2) for _ in workers]
        self.assertEqual(sum(outcomes), 2)
        ledger = json.loads(path.read_text())
        self.assertEqual(len(ledger['attempts']), 2)
        self.assertEqual(ledger['max_calls'], 4)
        self.assertEqual(sum((Decimal(item['reserved_usd']) for item in ledger['attempts']), Decimal(0)), Decimal(cap))

    def test_transport_header_timeout_and_redirect_policy(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self, n):
                return b'{"totalTokens":100}'

        with patch.object(m.urllib.request, 'build_opener') as build:
            build.return_value.open.return_value = Response()
            self.assertEqual(m.post('countTokens', {}, 'fake-secret', timeout=913), {'totalTokens': 100})
            request = build.return_value.open.call_args.args[0]
            self.assertNotIn('fake-secret', request.full_url)
            self.assertEqual(request.get_header('X-goog-api-key'), 'fake-secret')
            self.assertEqual(build.return_value.open.call_args.kwargs['timeout'], 913)
        self.assertIsNone(m.NoRedirect().redirect_request(None, None, 302, None, None, 'https://example.com'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
