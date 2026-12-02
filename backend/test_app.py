"""Backend tests. Run with no API key and with or without data/argrewrite/ present:

    python -m unittest discover -s backend

Tests never call the model and never write to data/state/.
"""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

import app as appmod
from app import app, QUESTIONS, validate, validate_feedback

NO_KEY = {'ANTHROPIC_API_KEY': '', 'ANTHROPIC_AUTH_TOKEN': ''}


class Base(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.tmp = tempfile.TemporaryDirectory()
        self.prerun = Path(self.tmp.name) / 'prerun'
        self.prerun.mkdir()
        self.patches = [patch.object(appmod, 'STATE_DIR', Path(self.tmp.name) / 'state'), patch.dict('os.environ', NO_KEY)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class LegacyTests(Base):
    def test_questions(self):
        self.assertEqual(len(self.client.get('/api/questions').json), 3)

    def test_unknown(self):
        self.assertEqual(self.client.post('/api/compare', json={'questionId': 'bad'}).status_code, 404)

    def test_empty(self):
        self.assertEqual(self.client.post('/api/compare', json={'questionId': '0', 'response': ''}).status_code, 400)

    def test_offline_demo(self):
        d = self.client.post('/api/compare', json={'questionId': '0', 'response': QUESTIONS[0]['examples'][0]['response']}).json
        self.assertEqual(d['basic']['total'], 3)
        self.assertEqual(d['aligned']['total'], 5)

    def test_custom_requires_key(self):
        self.assertEqual(self.client.post('/api/compare', json={'questionId': '0', 'response': 'custom'}).status_code, 503)


class ValidateTests(unittest.TestCase):
    rubric = [{'id': 'a', 'min': 1, 'max': 4}, {'id': 'b', 'max': 3}]

    def good(self, sa=2, sb=0):
        return {'items': [{'id': 'a', 'score': sa, 'explanation': 'x'}, {'id': 'b', 'score': sb, 'explanation': 'y'}], 'feedback': 'f', 'usedMetadata': ['n1', 'bogus']}

    def test_totals_and_metadata_filter(self):
        out = validate(self.good(), self.rubric, [{'id': 'n1'}])
        self.assertEqual(out['total'], 2)
        self.assertEqual(out['usedMetadata'], ['n1'])

    def test_min_bound_enforced(self):
        with self.assertRaises(ValueError):
            validate(self.good(sa=0), self.rubric, None)

    def test_zero_allowed_without_min(self):
        self.assertEqual(validate(self.good(sa=1, sb=0), self.rubric, None)['total'], 1)

    def test_max_bound_and_ids(self):
        with self.assertRaises(ValueError):
            validate(self.good(sb=4), self.rubric, None)
        bad = self.good(); bad['items'][0]['id'] = 'zzz'
        with self.assertRaises(ValueError):
            validate(bad, self.rubric, None)

    def test_no_metadata_clears_used(self):
        self.assertEqual(validate(self.good(), self.rubric, None)['usedMetadata'], [])


class FeedbackTests(unittest.TestCase):
    rubric = [{'id': 'a', 'max': 4}, {'id': 'b', 'max': 4}]

    def test_valid(self):
        out = validate_feedback({'items': [{'id': 'a', 'feedback': 'x'}, {'id': 'b', 'feedback': 'y'}, {'id': 'zzz', 'feedback': 'ignored'}], 'overall': 'o'}, self.rubric)
        self.assertEqual(out, {'feedbackItems': {'a': 'x', 'b': 'y'}, 'studentFeedback': 'o'})

    def test_missing_item_rejected(self):
        with self.assertRaises(ValueError):
            validate_feedback({'items': [{'id': 'a', 'feedback': 'x'}], 'overall': 'o'}, self.rubric)

    def test_replay_results_have_no_feedback_fields(self):
        import json
        from pathlib import Path
        p = Path(__file__).with_name('results') / 'essay-1.json'
        if p.exists():
            r = next(iter(json.loads(p.read_text())['results'].values()))
            self.assertNotIn('feedbackItems', r['aligned'])


class UploadTests(Base):
    """Live calibration: zip parsing and the endpoint, with the grader and the pipeline's model call mocked."""
    rubric = appmod.ASSIGNMENTS['essay-1']['rubric']

    def make_zip(self, rows, essays, scores_name='scores.csv', folder=''):
        import io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            if rows is not None:
                z.writestr(folder + scores_name, rows)
            for sid, text in essays.items():
                z.writestr(f'{folder}essays/{sid}.txt', text)
        return buf.getvalue()

    def header(self, two_raters=True):
        cids = [r['id'] for r in self.rubric]
        return 'id,' + (','.join(f'c_{c}' for c in cids) + ',' + ','.join(f'm_{c}' for c in cids) if two_raters else ','.join(cids))

    def test_parse_two_raters_and_single(self):
        rows = self.header() + '\n7,' + ','.join(['3'] * 10) + ',' + ','.join(['2'] * 10) + '\n'
        essays, humans = appmod.parse_upload(self.make_zip(rows, {'7': 'An essay.'}), self.rubric)
        self.assertEqual(essays, {'7': 'An essay.'})
        self.assertEqual(humans['7']['totals'], {'c': 30, 'm': 20, 'mean': 25.0})
        rows = self.header(False) + '\n8,' + ','.join(['4'] * 10) + '\n'
        essays, humans = appmod.parse_upload(self.make_zip(rows, {'8': 'x'}, folder='past/'), self.rubric)
        self.assertEqual(humans['8']['c'], humans['8']['m'])

    def test_parse_errors(self):
        with self.assertRaisesRegex(ValueError, 'zip'):
            appmod.parse_upload(b'not a zip', self.rubric)
        with self.assertRaisesRegex(ValueError, 'scores.csv'):
            appmod.parse_upload(self.make_zip(None, {'1': 'x'}), self.rubric)
        rows = self.header() + '\n7,' + ','.join(['3'] * 20) + '\n'
        with self.assertRaisesRegex(ValueError, 'missing'):
            appmod.parse_upload(self.make_zip(rows, {}), self.rubric)
        rows = self.header() + '\n7,' + ','.join(['9'] * 20) + '\n'
        with self.assertRaisesRegex(ValueError, 'out of range'):
            appmod.parse_upload(self.make_zip(rows, {'7': 'x'}), self.rubric)
        rows = 'id,prompt\n7,3\n'
        with self.assertRaisesRegex(ValueError, 'thesis'):
            appmod.parse_upload(self.make_zip(rows, {'7': 'x'}), self.rubric)

    def test_live_endpoint_requires_key_and_file(self):
        r = self.client.post('/api/assignments/essay-1/calibrate', data={'file': (__import__('io').BytesIO(b'x'), 'u.zip')}, content_type='multipart/form-data')
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self.client.post('/api/assignments/essay-1/calibrate', json={'replay': False}).status_code, 400)

    @patch.dict('os.environ', {'ANTHROPIC_API_KEY': 'test'})
    def test_live_endpoint_end_to_end_mocked(self):
        import calibrate
        cids = [r['id'] for r in self.rubric]
        rows = self.header() + '\n' + '\n'.join(f'{i},' + ','.join(['2'] * 20) for i in range(1, 7)) + '\n'
        essays = {str(i): f'Essay number {i}. Self-driving cars are debated. ' * 5 for i in range(1, 7)}
        def fake_grade(ctx, text, md):
            return {'items': [{'id': c, 'score': 3, 'explanation': 'lenient'} for c in cids], 'feedback': 'f', 'usedMetadata': [], 'total': 30}
        def fake_model(system, payload, label):
            return {'note': f'{label}: raters gave 2.', 'evidence': 'all 2s', 'anchors': [{'writer': 1, 'level': 2, 'quote': 'Essay number 1.', 'comment': 'c'}]}
        with patch.object(appmod, 'safe_grade', side_effect=fake_grade), patch.object(calibrate, 'call_model', side_effect=fake_model), \
             patch.object(appmod, 'HERE', Path(self.tmp.name) / 'backend'):
            (Path(self.tmp.name) / 'backend').mkdir()
            r = self.client.post('/api/assignments/essay-1/calibrate', data={'file': (__import__('io').BytesIO(self.make_zip(rows, essays)), 'u.zip')}, content_type='multipart/form-data')
        self.assertEqual(r.status_code, 200, r.json)
        md = r.json['metadata']
        self.assertEqual(r.json['mode'], 'live')
        self.assertTrue(any(n['id'] == 'norms-1' for n in md['notes']))
        self.assertEqual(len(md['notes']), 5)  # norms + 4 targets
        self.assertTrue(all(a['excerpt'] == 'Essay number 1.' for a in md['anchors']))
        self.assertTrue(self.client.get('/api/assignments/essay-1').json['hasMetadata'])
        self.assertEqual(appmod.grader_metadata('essay-1')[-1]['anchor']['excerpt'], 'Essay number 1.')


class CourseTests(Base):
    def test_course_lists_two_assignments(self):
        d = self.client.get('/api/course').json
        self.assertEqual([a['id'] for a in d['assignments']], ['quiz-1', 'essay-1'])
        self.assertFalse(d['credentials'])
        quiz = d['assignments'][0]
        self.assertTrue(quiz['dataAvailable'])
        self.assertEqual(quiz['submitted'], 3)

    def test_unknown_assignment(self):
        self.assertEqual(self.client.get('/api/assignments/nope').status_code, 404)
        self.assertEqual(self.client.get('/api/assignments/nope/submissions').status_code, 404)

    def test_quiz_assignment_and_submissions(self):
        a = self.client.get('/api/assignments/quiz-1').json
        self.assertEqual(a['kind'], 'questions')
        self.assertEqual(len(a['questions']), 3)
        rows = self.client.get('/api/assignments/quiz-1/submissions').json
        self.assertEqual(len(rows), 3)
        self.assertIsNone(rows[0]['ai'])
        d = self.client.get(f'/api/assignments/quiz-1/submissions/{rows[0]["id"]}').json
        self.assertEqual(d['text'], QUESTIONS[0]['examples'][0]['response'])
        self.assertEqual(self.client.get('/api/assignments/quiz-1/submissions/q99').status_code, 404)

    def test_essay_rubric_has_bounds(self):
        a = self.client.get('/api/assignments/essay-1').json
        self.assertEqual(len(a['rubric']), 10)
        self.assertTrue(all(r['min'] == 1 and r['max'] == 4 and len(r['levels']) == 4 for r in a['rubric']))

    def test_essay_without_data_is_503(self):
        with patch.object(appmod.argrewrite, 'available', return_value=False):
            d = self.client.get('/api/course').json
            self.assertFalse(d['assignments'][1]['dataAvailable'])
            r = self.client.get('/api/assignments/essay-1/submissions')
            self.assertEqual(r.status_code, 503)
            self.assertIn('README', r.json['error'])
            self.assertEqual(self.client.post('/api/assignments/essay-1/grade', json={'all': True, 'replay': True}).status_code, 503)

    @unittest.skipUnless(appmod.argrewrite.available() and appmod.argrewrite.load_split(), 'needs data/argrewrite and split.json')
    def test_essay_submissions_with_data(self):
        rows = self.client.get('/api/assignments/essay-1/submissions').json
        self.assertEqual(len(rows), 17)
        self.assertTrue(all(r['human']['c'] and r['name'] for r in rows))
        d = self.client.get(f'/api/assignments/essay-1/submissions/{rows[0]["id"]}').json
        self.assertGreater(len(d['text']), 200)
        self.assertEqual(set(d['human']['mean']), {r['id'] for r in appmod.ASSIGNMENTS['essay-1']['rubric']})
        self.assertIn('strengths', d['feedback'])

    def test_grading_requires_key(self):
        self.assertEqual(self.client.post('/api/assignments/quiz-1/grade', json={'submissionId': 'q0'}).status_code, 503)
        self.assertEqual(self.client.post('/api/assignments/quiz-1/grade', json={'all': True}).status_code, 503)
        self.assertEqual(self.client.post('/api/assignments/quiz-1/compare', json={'questionId': '0', 'response': 'x'}).status_code, 503)

    def test_compare_validation(self):
        self.assertEqual(self.client.post('/api/assignments/quiz-1/compare', json={'response': 'x'}).status_code, 400)
        self.assertEqual(self.client.post('/api/assignments/quiz-1/compare', json={'questionId': '0', 'response': ''}).status_code, 400)


class MetadataTests(Base):
    def test_quiz_metadata_from_fixtures(self):
        d = self.client.get('/api/assignments/quiz-1/metadata').json
        self.assertEqual(len(d['notes']), 3)

    def test_essay_metadata_empty_then_put(self):
        self.assertEqual(self.client.get('/api/assignments/essay-1/metadata').json['notes'], [])
        self.assertEqual(self.client.put('/api/assignments/essay-1/metadata', json={'notes': 'bad'}).status_code, 400)
        self.assertEqual(self.client.put('/api/assignments/essay-1/metadata', json={'notes': [{'id': 1}]}).status_code, 400)
        body = {'notes': [{'id': 'evidence-1', 'criterion': 'evidence', 'note': 'One relevant quotation earns a 3.'}],
                'anchors': [{'id': 'bad-anchor', 'criterion': 'evidence', 'score': 3, 'writer': 999999, 'draft': 1, 'span': [0, 10]}]}
        d = self.client.put('/api/assignments/essay-1/metadata', json=body).json
        self.assertEqual(d['notes'][0]['id'], 'evidence-1')
        self.assertEqual(d['anchors'], [])
        self.assertEqual(d['droppedAnchors'], 1)
        self.assertTrue(self.client.get('/api/assignments/essay-1').json['hasMetadata'])
        self.assertEqual(appmod.grader_metadata('essay-1')[0]['id'], 'evidence-1')
        self.assertTrue(self.client.delete('/api/assignments/essay-1/state').json['ok'])
        self.assertEqual(self.client.get('/api/assignments/essay-1/metadata').json['notes'], [])

    def test_calibrate_replay_without_prerun_is_404(self):
        with patch.object(appmod, "PRERUN_METADATA", self.prerun):
            r = self.client.post('/api/assignments/essay-1/calibrate', json={'replay': True})
            self.assertEqual(r.status_code, 404)
        self.assertEqual(self.client.post('/api/assignments/essay-1/calibrate', json={'replay': False}).status_code, 400)

    def test_calibrate_replay_loads_prerun(self):
        src = self.prerun / "essay-1.json"
        src.write_text(json.dumps({'notes': [{'id': 'n1', 'criterion': 'thesis', 'note': 'x'}], 'anchors': [], 'generatedFrom': {'chunks': [1]}}))
        with patch.object(appmod, "PRERUN_METADATA", self.prerun):
            d = self.client.post('/api/assignments/essay-1/calibrate', json={}).json
        self.assertEqual(len(d['steps']), 6)
        self.assertEqual(d['metadata']['notes'][0]['id'], 'n1')
        self.assertTrue(self.client.get('/api/assignments/essay-1').json['hasMetadata'])

    def test_grade_replay_without_prerun_is_404(self):
        with patch.object(appmod, "PRERUN_RESULTS", self.prerun):
            self.assertEqual(self.client.post('/api/assignments/quiz-1/grade', json={'all': True, 'replay': True}).status_code, 404)

    def test_grade_replay_loads_prerun(self):
        src = self.prerun / "quiz-1.json"
        res = {'basic': {'total': 3, 'items': [], 'feedback': '', 'usedMetadata': []}, 'aligned': {'total': 5, 'items': [], 'feedback': '', 'usedMetadata': ['note-1']}}
        src.write_text(json.dumps({'results': {'q0': res}, 'summary': {'n': 1}}))
        with patch.object(appmod, "PRERUN_RESULTS", self.prerun):
            d = self.client.post('/api/assignments/quiz-1/grade', json={'all': True, 'replay': True}).json
        self.assertEqual(d['results']['q0']['mode'], 'replay')
        rows = self.client.get('/api/assignments/quiz-1/submissions').json
        self.assertEqual(rows[0]['ai']['aligned']['total'], 5)
        self.assertEqual(self.client.get('/api/assignments/quiz-1/results').json['q0']['aligned']['usedMetadata'], ['note-1'])
        self.assertEqual(self.client.get('/api/assignments/nope/results').status_code, 404)
        self.assertEqual(self.client.get('/api/course').json['assignments'][0]['graded'], 1)


if __name__ == '__main__':
    unittest.main()
