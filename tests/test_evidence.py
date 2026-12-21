"""No value may be filled in unless the worker's note supports it."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evidence
import server


def judge(note, field, value, quote=None):
    proposal = {field: {'value': value, 'evidence': quote if quote is not None else note}}
    if field == 'follow_up_type': proposal['follow_up_required'] = {'value': True, 'evidence': quote or note}
    return evidence.review(note, proposal)[field]


class NeverFilledTests(unittest.TestCase):
    """Tricky wording that must not be filled in automatically."""
    CASES = [
        ('The family is doing well.', 'water_source', 'well'),
        ('The family uses soap and is doing well.', 'water_source', 'well'),
        ('The borehole is broken, they now fetch from a stream.', 'water_source', 'borehole'),
        ('The borehole, which broke last month, was used by everyone.', 'water_source', 'borehole'),
        ('There is no tap in the compound.', 'water_source', 'tap'),
        ("They don’t use the tap.", 'water_source', 'tap'),
        ('They no longer use the well.', 'water_source', 'well'),
        ('They used to fetch from the river.', 'water_source', 'surface_water'),
        ('The family wants to use a borehole.', 'water_source', 'borehole'),
        ('Dem borehole don spoil.', 'water_source', 'borehole'),
        ('The house is 10 metres from a borehole.', 'water_source', 'borehole'),
        ('They use the tap. Sometimes they fetch from a stream.', 'water_source', 'tap'),
        ('Nobody uses the well.', 'water_source', 'well'),
        ('Two of the five people were present.', 'people_present', 5),
        ('Twenty-five people were present.', 'people_present', 5),
        ('Five or six people were present.', 'people_present', 6),
        ('About 10 people were present.', 'people_present', 10),
        ('Five people were not present.', 'people_present', 5),
        ('Thirty people live in the house.', 'people_present', 30),
        ('One hundred people were present.', 'people_present', 1),
        ('Two people were present at each home.', 'people_present', 2),
        ('Two adults and three children were present.', 'people_present', 3),
        ('We will visit three households next week.', 'households_visited', 3),
        ('We could not visit two households.', 'households_visited', 2),
        ('We visited five households. Two people were present.', 'households_visited', 2),
        ('No follow-up is needed.', 'follow_up_required', True),
        ('They came back from the clinic.', 'follow_up_required', True),
        ('Not sure if a follow-up is needed.', 'follow_up_required', True),
        ('This was a follow-up visit.', 'follow_up_required', True),
        ('Do not forget to come back.', 'follow_up_required', False),
        ('No one was home please come back.', 'follow_up_required', False),
        ('Only the clinic uses the borehole.', 'water_source', 'borehole'),
        ('Ten people were expected to be present.', 'people_present', 10),
        ('I was asked to visit six households and finished two.', 'households_visited', 6),
        ('Family will come back to the clinic on Monday.', 'follow_up_required', True),
        ('They use a tap at work, not at home.', 'water_source', 'tap'),
        ('The nurse visited HH-050 last month.', 'households_visited', 1),
        ('The father said we can come again anytime.', 'follow_up_required', True),
        ('Kada ku dawo.', 'follow_up_required', True),
        ('Visited HH-053 and met five people at home.', 'households_visited', 5),
        ('I visited house number 53.', 'household_code', 'HH-053'),
        ('I visited house number 53.', 'household_code', 'HH-054'),
        ('Visited HH-014 and HH-015.', 'household_code', 'HH-014'),
    ]

    def test_tricky_wording_is_never_filled_in(self):
        for note, field, value in self.CASES:
            with self.subTest(note=note, value=value):
                self.assertNotEqual(judge(note, field, value)['status'], 'supported')


class FilledTests(unittest.TestCase):
    """Plain wording that should be filled in, or the tool is no help."""
    CASES = [
        ('Visited HH-021.', 'household_code', 'HH-021'),
        ('Visited HH 021.', 'household_code', 'HH-021'),
        ('Visited HH-021.', 'households_visited', 1),
        ('Visited HH-053 and met five people at home.', 'households_visited', 1),
        ('I visited um house number 53 and there are only five people in their house and um the used tap water', 'water_source', 'tap'),
        ('I visited um house number 53 and there are only five people in their house', 'households_visited', 1),
        ('We visited five households today.', 'households_visited', 5),
        ('Four people were present.', 'people_present', 4),
        ('Twenty-five people were present.', 'people_present', 25),
        ('Six people were at home.', 'people_present', 6),
        ('5 were present', 'people_present', 5),
        ('Five pipo dey house.', 'people_present', 5),
        ('Mutane biyar suna nan.', 'people_present', 5),
        ('The borehole is broken, they now fetch from a stream.', 'water_source', 'surface_water'),
        ('There is no tap. They use a borehole.', 'water_source', 'borehole'),
        ('Dem dey use well water.', 'water_source', 'well'),
        ('Ruwa daga rijiya.', 'water_source', 'well'),
        ('Ruwa daga rijiyar burtsatse.', 'water_source', 'borehole'),
        ('Main water source was not recorded.', 'water_source', 'not_recorded'),
        ('Mother asked us to come back next week.', 'follow_up_required', True),
        ('Dem want make we come back.', 'follow_up_required', True),
        ('No follow-up needed.', 'follow_up_required', False),
        ('There is no need for us to come back.', 'follow_up_required', False),
        ('Follow-up is not required.', 'follow_up_required', False),
        ('They requested a follow-up health education visit.', 'follow_up_type', 'health_education'),
    ]

    def test_plain_wording_is_filled_in_with_words_from_the_note(self):
        for note, field, value in self.CASES:
            with self.subTest(note=note, value=value):
                result = judge(note, field, value)
                self.assertEqual((result['status'], result['value']), ('supported', value), result['reason'])
                self.assertIn(result['evidence'], note)


class QuoteTests(unittest.TestCase):
    def test_invented_quote_is_rejected(self):
        self.assertEqual(judge('Visited HH-014.', 'people_present', 9, 'Nine people were present')['status'], 'unsupported')

    def test_part_of_a_word_is_not_a_quote(self):
        self.assertIsNone(evidence.Reading('Nineteen people came.').locate('teen people'))

    def test_quote_ignores_case_spacing_and_curly_apostrophes(self):
        self.assertIsNotNone(evidence.Reading("The family’s  tap works").locate("the family's tap works."))

    def test_plausible_reading_is_left_for_the_worker(self):
        result = judge('The mother and her two children were in.', 'people_present', 3)
        self.assertEqual((result['status'], result['value']), ('check', 3))

    def test_wrong_types_are_rejected(self):
        for field, value in [('people_present', True), ('people_present', '5'), ('people_present', 5000), ('water_source', ['tap']), ('follow_up_required', 'yes'), ('household_code', 14)]:
            with self.subTest(field=field, value=value):
                self.assertEqual(judge('5 people were present, yes tap 14.', field, value)['status'], 'unsupported')


class ExtractTests(unittest.TestCase):
    OLLAMA = {'AI_PROVIDER': 'ollama', 'OLLAMA_MODEL': 'gemma3:1b'}

    def extract(self, note, reply):
        content = reply if isinstance(reply, str) else json.dumps(reply)
        with patch.dict(os.environ, self.OLLAMA), patch('server.post_json', return_value={'message': {'content': content}}):
            return server.extract(note)

    def test_fully_invented_reply_fills_nothing(self):
        note = 'Visited HH-014. Water source was not recorded.'
        reply = {'household_code': 'HH-999', 'households_visited': 3, 'people_present': 9, 'water_source': 'tap', 'follow_up_required': False, 'follow_up_type': None}
        for shape in (reply, {k: {'value': v, 'evidence': 'Nine people at HH-999 use a tap'} for k, v in reply.items()}):
            result = self.extract(note, shape)
            self.assertEqual(set(result['draft'].values()), {None})
            self.assertEqual(len(result['issues']), 5)

    def test_suggestions_to_check_are_not_in_the_draft(self):
        result = self.extract('The mother and her two children were in.', {'people_present': {'value': 3, 'evidence': 'The mother and her two children were in'}})
        self.assertIsNone(result['draft']['people_present'])
        self.assertEqual(result['fields']['people_present']['value'], 3)

    def test_unreadable_reply_falls_back_to_safe_rules(self):
        result = self.extract('Visited HH-021. The family is doing well. No follow-up needed.', 'Sorry, here are some facts.')
        self.assertEqual(result['extraction_mode'], 'explicit_facts_fallback')
        self.assertEqual(result['draft']['household_code'], 'HH-021')
        self.assertIsNone(result['draft']['water_source'])
        self.assertIs(result['draft']['follow_up_required'], False)


class FailureTests(unittest.TestCase):
    def message(self, error):
        return server.explain_ai_failure(error)

    def test_each_failure_says_what_went_wrong(self):
        from io import BytesIO
        from urllib.error import HTTPError, URLError
        http = lambda code, text: HTTPError('u', code, 'x', {}, BytesIO(json.dumps({'error': text}).encode()))
        self.assertIn('not running', self.message(URLError(ConnectionRefusedError()))[0])
        self.assertIn('too long', self.message(TimeoutError())[0])
        self.assertIn('too long', self.message(URLError(TimeoutError()))[0])
        self.assertIn('not installed', self.message(http(404, 'model not found'))[0])
        self.assertIn('ollama pull', self.message(http(404, 'model not found'))[1])
        self.assertIn('memory', self.message(http(500, 'model requires more system memory'))[0])

    def test_ollama_gets_enough_time_and_stays_loaded(self):
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'gemma3:1b'}), patch('server.post_json', return_value={}) as call:
            server.ask_ollama('note')
        self.assertGreaterEqual(call.call_args.kwargs['timeout'], 300)
        self.assertEqual(call.call_args.args[1]['keep_alive'], '30m')

    def test_missing_fields_may_be_null(self):
        result = evidence.review('Visited HH-014.', {'household_code': {'value': 'HH-014', 'evidence': 'HH-014'}, 'water_source': None})
        self.assertEqual((result['household_code']['status'], result['water_source']['status']), ('supported', 'missing'))


class GeminiTests(unittest.TestCase):
    ENV = {'AI_PROVIDER': 'gemini', 'GEMINI_API_KEY': 'test-key'}
    ANSWER = {**{f: None for f in evidence.FIELDS}, 'household_code': {'value': 'HH-014', 'evidence': 'HH-014'}}

    def reply(self, *parts): return {'candidates': [{'content': {'parts': list(parts)}}]}

    def failure(self, code, text):
        from io import BytesIO
        from urllib.error import HTTPError
        return HTTPError('u', code, 'x', {}, BytesIO(json.dumps({'error': {'message': text}}).encode()))

    def extract(self, *outcomes):
        with patch.dict(os.environ, self.ENV), patch('server.time.sleep'), patch('server.post_json', side_effect=outcomes) as call:
            return server.extract('Visited HH-014.'), call

    def test_reads_the_answer_and_ignores_the_models_thinking(self):
        result, call = self.extract(self.reply({'text': 'hmm {', 'thought': True}, {'text': json.dumps(self.ANSWER)}))
        self.assertEqual(result['draft']['household_code'], 'HH-014')
        url, payload, headers = call.call_args.args
        self.assertNotIn('test-key', url + json.dumps(payload))
        self.assertEqual(headers, {'x-goog-api-key': 'test-key'})

    def test_busy_slow_or_used_up_models_are_passed_over(self):
        good = self.reply({'text': json.dumps(self.ANSWER)})
        result, call = self.extract(self.failure(503, 'high demand'), TimeoutError(), good)
        self.assertEqual((result['draft']['household_code'], result['model']), ('HH-014', server.gemini_models()[2]))
        self.assertIn(server.gemini_models()[1], call.call_args_list[1].args[0])

    def test_all_models_busy_is_explained(self):
        from urllib.error import HTTPError
        with patch.dict(os.environ, self.ENV), patch('server.time.sleep'), patch('server.post_json', side_effect=lambda *a, **k: (_ for _ in ()).throw(self.failure(503, 'x'))) as call:
            with self.assertRaises(HTTPError) as caught: server.ask_gemini('Visited HH-014.')
        self.assertEqual(call.call_count, 2 * len(server.gemini_models()))
        self.assertIn('busy', server.explain_ai_failure(caught.exception)[0])

    def test_retries_without_the_strict_format(self):
        good = self.reply({'text': json.dumps(self.ANSWER)})
        result, call = self.extract(self.failure(400, 'schema not supported'), good)
        self.assertEqual((result['model'], call.call_count), ('gemma-4-26b-a4b-it', 2))

    def test_bad_key_is_explained_and_not_retried(self):
        from urllib.error import HTTPError
        with patch.dict(os.environ, self.ENV), patch('server.post_json', side_effect=self.failure(400, 'API key not valid.')) as call:
            with self.assertRaises(HTTPError) as caught: server.ask_gemini('Visited HH-014.')
        self.assertEqual(call.call_count, 1)
        self.assertIn('not set up', server.explain_ai_failure(caught.exception)[0])
        self.assertIn('limit', server.explain_ai_failure(self.failure(429, 'quota'))[0])

    def test_word_rules_stand_in_when_the_ai_is_down_and_say_so(self):
        with patch.dict(os.environ, self.ENV), patch('server.ask_gemini', side_effect=TimeoutError()):
            result = server.extract('Visited HH-014. The family is doing well.')
            self.assertEqual((result['extraction_mode'], result['draft']['household_code'], result['draft']['water_source']), ('ai_unavailable_fallback', 'HH-014', None))
            with self.assertRaises(TimeoutError): server.extract('Nothing the rules can use.')

    def test_missing_key_means_the_ai_is_not_offered(self):
        with patch.dict(os.environ, {'AI_PROVIDER': 'gemini', 'GEMINI_API_KEY': ''}):
            self.assertFalse(server.ai_ready())


class LimitTests(unittest.TestCase):
    def test_daily_limits_protect_the_ai_credit(self):
        with patch.dict(os.environ, {'AI_DAILY_LIMIT': '3', 'AI_VISITOR_DAILY_LIMIT': '2'}):
            limiter = server.DailyLimit()
            self.assertEqual([limiter.allow(v, 1) for v in ('a', 'a', 'a', 'b', 'c')], [True, True, False, True, False])
            self.assertTrue(limiter.allow('a', 2))


if __name__ == '__main__':
    unittest.main()
