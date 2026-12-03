"""Backend tests. Run with no API key and with or without data/argrewrite/ present:

    python -m unittest discover -s backend

Tests never call the model and never write to data/state/. Most tests patch the ArgRewrite
loader with a three-writer fake dataset so they do not depend on the real download.
"""
import io, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

import app as appmod
from app import app, validate, validate_feedback

NO_KEY = {'ANTHROPIC_API_KEY': '', 'ANTHROPIC_AUTH_TOKEN': '', 'FIREWORKS_API_KEY': ''}  # no credentials for either provider
WITH_KEY = {'ANTHROPIC_API_KEY': 'test', 'FIREWORKS_API_KEY': 'test'}  # credentials for whichever provider .env selects
ds = appmod.datasets
REAL_AVAILABLE, REAL_TEXT = ds.available, ds.text  # captured before any patch
RUBRIC = appmod.ASSIGNMENTS['essay-1']['rubric']
CIDS = [r['id'] for r in RUBRIC]

FAKE_SPLIT = {'dataset': 'fake', 'seed': 0, 'train': {'chunks': [[4], [5], [6]], 'all': [4, 5, 6]}, 'test': [1, 2, 3]}
FAKE_TEXT = {w: f'Essay number {w}. Self-driving cars are debated. ' * 6 for w in (1, 2, 3, 4, 5, 6)}


def fake_human(writer, draft=1):
    c = {cid: 2 for cid in CIDS}
    m = {cid: 3 if writer % 2 else 2 for cid in CIDS}
    mean = {cid: (c[cid] + m[cid]) / 2 for cid in CIDS}
    return {'c': c, 'm': m, 'mean': mean, 'totals': {'c': sum(c.values()), 'm': sum(m.values()), 'mean': sum(mean.values())}}


def fake_submission(a, sid):
    w = int(sid) if str(sid).isdigit() else None
    if w not in FAKE_TEXT:
        return None
    return {'id': str(w), 'text': FAKE_TEXT[w], 'human': fake_human(w), 'feedback': {'strengths': ['s'], 'improvements': ['i']}}


FAKE_SPLIT_STR = {'train': {'chunks': [['4'], ['5'], ['6']], 'all': ['4', '5', '6']}, 'test': ['1', '2', '3']}


class Base(unittest.TestCase):
    """Temp state dir, no key, fake dataset."""
    def setUp(self):
        self.client = app.test_client()
        self.tmp = tempfile.TemporaryDirectory()
        self.prerun = Path(self.tmp.name) / 'prerun'
        self.prerun.mkdir()
        self.patches = [
            patch.object(appmod, 'STATE_DIR', Path(self.tmp.name) / 'state'),
            patch.dict('os.environ', NO_KEY),
            patch.object(ds, 'available', side_effect=lambda a: True),
            patch.object(ds, 'split', side_effect=lambda a: FAKE_SPLIT_STR),
            patch.object(ds, 'submission', side_effect=fake_submission),
            patch.object(ds, 'text', side_effect=lambda a, sid: FAKE_TEXT[int(sid)]),
            patch.object(ds, 'name', side_effect=lambda a, sid: f'Student {sid}'),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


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
        p = Path(__file__).with_name('results') / 'essay-1.json'
        if p.exists():
            r = next(iter(json.loads(p.read_text())['results'].values()))
            self.assertNotIn('feedbackItems', r['aligned'])


class DraftOverrideTests(unittest.TestCase):
    """The runner's --draft must select a different essay than the assignment's default draft."""
    def test_draft_override_wins(self):
        import datasets
        a = {'id': 'essay-1', 'source': {'dataset': 'argrewrite', 'draft': 1}, 'draft': 1}
        self.assertEqual(datasets._ar_draft(a), 1)
        self.assertEqual(datasets._ar_draft(dict(a, draft=3)), 3)
        calls = []
        with patch.object(datasets.argrewrite, 'submission', side_effect=lambda w, d: calls.append(d) or {'text': 't', 'human': {}, 'feedback': None}):
            datasets.submission(dict(a, draft=2), '5')
        self.assertEqual(calls, [2])


class CourseTests(Base):
    def test_course_lists_visible_assignments(self):
        d = self.client.get('/api/course').json
        self.assertEqual([a['id'] for a in d['assignments']], ['essay-1', 'saq-1'])
        self.assertNotIn('saq-2', [a['id'] for a in d['assignments']])
        self.assertEqual(self.client.get('/api/assignments/saq-2').status_code, 200)  # hidden but served
        self.assertFalse(d['credentials'])
        a = d['assignments'][0]
        self.assertTrue(a['dataAvailable'])
        self.assertEqual((a['submitted'], a['graded'], a['status']), (3, 0, 'Not started'))

    def test_unknown_assignment(self):
        for url in ('/api/assignments/nope', '/api/assignments/nope/submissions', '/api/assignments/nope/metadata', '/api/assignments/nope/results'):
            self.assertEqual(self.client.get(url).status_code, 404, url)

    def test_assignment_and_rubric(self):
        a = self.client.get('/api/assignments/essay-1').json
        self.assertEqual(len(a['rubric']), 10)
        self.assertTrue(all(r['min'] == 1 and r['max'] == 4 and len(r['levels']) == 4 for r in a['rubric']))
        self.assertIn('prerun', a)
        self.assertFalse(a['hasMetadata'])

    def test_submissions_and_detail(self):
        rows = self.client.get('/api/assignments/essay-1/submissions').json
        self.assertEqual([r['id'] for r in rows], ['1', '2', '3'])
        self.assertTrue(all(r['name'] and r['human']['mean'] and r['ai'] is None for r in rows))
        d = self.client.get('/api/assignments/essay-1/submissions/2').json
        self.assertEqual(d['text'], FAKE_TEXT[2])
        self.assertEqual(set(d['human']['mean']), set(CIDS))
        self.assertIn('strengths', d['feedback'])
        self.assertIsNone(d['result'])
        self.assertEqual(self.client.get('/api/assignments/essay-1/submissions/9').status_code, 404)
        self.assertEqual(self.client.get('/api/assignments/essay-1/submissions/abc').status_code, 404)

    def test_without_data_is_503(self):
        with patch.object(ds, 'available', side_effect=lambda a: False):
            d = self.client.get('/api/course').json
            self.assertFalse(d['assignments'][0]['dataAvailable'])
            r = self.client.get('/api/assignments/essay-1/submissions')
            self.assertEqual(r.status_code, 503)
            self.assertIn('README', r.json['error'])
            self.assertEqual(self.client.get('/api/assignments/essay-1/submissions/1').status_code, 503)
            self.assertEqual(self.client.post('/api/assignments/essay-1/grade', json={'all': True, 'replay': True}).status_code, 503)
            self.assertEqual(self.client.post('/api/assignments/essay-1/compare', json={'submissionId': '1'}).status_code, 503)

    def test_live_paths_require_key(self):
        self.assertEqual(self.client.post('/api/assignments/essay-1/grade', json={'submissionId': '1'}).status_code, 503)
        self.assertEqual(self.client.post('/api/assignments/essay-1/grade', json={'all': True}).status_code, 503)
        self.assertEqual(self.client.post('/api/assignments/essay-1/compare', json={'submissionId': '1'}).status_code, 503)
        self.assertEqual(self.client.post('/api/assignments/essay-1/compare', json={'response': 'pasted text'}).status_code, 503)

    def test_compare_validation(self):
        self.assertEqual(self.client.post('/api/assignments/essay-1/compare', json={'response': ''}).status_code, 400)
        self.assertEqual(self.client.post('/api/assignments/essay-1/compare', json={}).status_code, 400)
        self.assertEqual(self.client.post('/api/assignments/essay-1/compare', json={'submissionId': '9'}).status_code, 404)

    @patch.dict('os.environ', WITH_KEY)
    def test_grade_one_live_mocked(self):
        def fake_grade(ctx, text, md):
            return {'items': [{'id': c, 'score': 2, 'explanation': 'e'} for c in CIDS], 'feedback': 'f', 'usedMetadata': [], 'total': 20}
        with patch.object(appmod, 'safe_grade', side_effect=fake_grade), patch.object(appmod, 'feedback', side_effect=lambda *a: {'feedbackItems': {c: 'fb' for c in CIDS}, 'studentFeedback': 'overall'}):
            r = self.client.post('/api/assignments/essay-1/grade', json={'submissionId': '1'})
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual(r.json['aligned']['feedbackItems']['thesis'], 'fb')
        self.assertEqual(r.json['mode'], 'live')
        d = self.client.get('/api/assignments/essay-1/submissions/1').json
        self.assertEqual(d['result']['basic']['total'], 20)
        self.assertEqual(self.client.get('/api/course').json['assignments'][0]['graded'], 1)
        self.assertEqual(self.client.get('/api/course').json['assignments'][0]['status'], 'AI graded')

    @patch.dict('os.environ', WITH_KEY)
    def test_compare_live_mocked_returns_human(self):
        def fake_grade(ctx, text, md):
            return {'items': [{'id': c, 'score': 2, 'explanation': 'e'} for c in CIDS], 'feedback': 'f', 'usedMetadata': [], 'total': 20}
        with patch.object(appmod, 'safe_grade', side_effect=fake_grade), patch.object(appmod, 'feedback', side_effect=lambda *a: {'feedbackItems': {c: 'fb' for c in CIDS}, 'studentFeedback': 'o'}):
            r = self.client.post('/api/assignments/essay-1/compare', json={'submissionId': '2'})
            self.assertEqual(r.json['human']['totals']['mean'], fake_human(2)['totals']['mean'])
            r = self.client.post('/api/assignments/essay-1/compare', json={'response': 'pasted'})
            self.assertIsNone(r.json['human'])
        self.assertEqual(self.client.get('/api/assignments/essay-1/results').json, {})  # compare does not save


class MetadataTests(Base):
    def test_metadata_empty_then_put(self):
        self.assertEqual(self.client.get('/api/assignments/essay-1/metadata').json['notes'], [])
        self.assertEqual(self.client.put('/api/assignments/essay-1/metadata', json={'notes': 'bad'}).status_code, 400)
        self.assertEqual(self.client.put('/api/assignments/essay-1/metadata', json={'notes': [{'id': 1}]}).status_code, 400)
        body = {'notes': [{'id': 'evidence-1', 'criterion': 'evidence', 'note': 'One relevant quotation earns a 3.'}],
                'anchors': [{'id': 'ok', 'criterion': 'evidence', 'score': 3, 'writer': 4, 'draft': 1, 'span': [0, 15]},
                            {'id': 'bad-anchor', 'criterion': 'evidence', 'score': 3, 'writer': 999999, 'draft': 1, 'span': [0, 10]}]}
        body['referenceEdits'] = [{'id': 'evidence-ref-1', 'criterion': 'evidence', 'text': 'Accept one quotation.'}]
        with patch.object(ds, 'text', side_effect=lambda a, sid: FAKE_TEXT[int(sid)]):
            d = self.client.put('/api/assignments/essay-1/metadata', json=body).json
        self.assertEqual(d['notes'][0]['id'], 'evidence-1')
        self.assertEqual([a['excerpt'] for a in d['anchors']], ['Essay number 4.'])
        self.assertEqual(d['droppedAnchors'], 1)
        self.assertTrue(self.client.get('/api/assignments/essay-1').json['hasMetadata'])
        gm = appmod.grader_metadata('essay-1')
        self.assertEqual([m['id'] for m in gm], ['evidence-1', 'ok', 'evidence-ref-1'])
        self.assertEqual(gm[-1]['referenceEdit'], 'Accept one quotation.')
        self.assertEqual(self.client.put('/api/assignments/essay-1/metadata', json={'notes': [], 'referenceEdits': [{'id': 'x'}]}).status_code, 400)
        self.assertTrue(self.client.delete('/api/assignments/essay-1/state').json['ok'])
        self.assertEqual(self.client.get('/api/assignments/essay-1/metadata').json['notes'], [])

    def test_calibrate_replay_without_prerun_is_404(self):
        with patch.object(appmod, 'PRERUN_METADATA', self.prerun):
            self.assertEqual(self.client.post('/api/assignments/essay-1/calibrate', json={'replay': True}).status_code, 404)
        self.assertEqual(self.client.post('/api/assignments/essay-1/calibrate', json={'replay': False}).status_code, 400)

    def test_calibrate_replay_loads_prerun(self):
        (self.prerun / 'essay-1.json').write_text(json.dumps({'notes': [{'id': 'n1', 'criterion': 'thesis', 'note': 'x'}], 'anchors': [], 'generatedFrom': {'chunks': [1]}}))
        with patch.object(appmod, 'PRERUN_METADATA', self.prerun):
            d = self.client.post('/api/assignments/essay-1/calibrate', json={}).json
        self.assertEqual(d['mode'], 'replay')
        self.assertEqual(len(d['steps']), 6)
        self.assertEqual(d['metadata']['notes'][0]['id'], 'n1')
        self.assertTrue(self.client.get('/api/assignments/essay-1').json['hasMetadata'])

    def test_committed_prerun_metadata_resolves(self):
        """The real frozen file must load with every anchor resolved when the dataset is present."""
        p = appmod.PRERUN_METADATA / 'essay-1.json'
        self.assertTrue(p.exists())
        md = json.loads(p.read_text())
        self.assertGreaterEqual(len(md['notes']), 5)
        self.assertTrue(all('excerpt' not in a for a in md['anchors']), 'committed anchors must not inline essay text')
        a = appmod.ASSIGNMENTS['essay-1']
        if REAL_AVAILABLE(a):
            with patch.object(ds, 'text', side_effect=REAL_TEXT):
                resolved = appmod.resolve_anchors(md, a)
            self.assertEqual(resolved['droppedAnchors'], 0)
            self.assertTrue(all(len(a['excerpt']) > 20 for a in resolved['anchors']))

    def test_compare_replay_uses_prerun_without_a_key(self):
        res = {'basic': {'total': 20, 'items': [], 'feedback': 'b', 'usedMetadata': []}, 'aligned': {'total': 25, 'items': [], 'feedback': 'a', 'usedMetadata': ['n1']}}
        (self.prerun / 'essay-1.json').write_text(json.dumps({'results': {'1': res}}))
        with patch.object(appmod, 'PRERUN_RESULTS', self.prerun):
            r = self.client.post('/api/assignments/essay-1/compare', json={'submissionId': '1', 'replay': True})
            self.assertEqual(r.status_code, 200, r.json)
            self.assertTrue(r.json['replayed'])
            self.assertEqual(r.json['aligned']['total'], 25)
            self.assertEqual(r.json['human']['totals']['mean'], fake_human(1)['totals']['mean'])
            self.assertEqual(self.client.post('/api/assignments/essay-1/compare', json={'submissionId': '2', 'replay': True}).status_code, 404)
        # pasted text ignores replay and needs a key
        self.assertEqual(self.client.post('/api/assignments/essay-1/compare', json={'response': 'pasted', 'replay': True}).status_code, 503)

    def test_grade_replay_without_prerun_is_404(self):
        with patch.object(appmod, 'PRERUN_RESULTS', self.prerun):
            self.assertEqual(self.client.post('/api/assignments/essay-1/grade', json={'all': True, 'replay': True}).status_code, 404)

    def test_grade_replay_loads_prerun(self):
        res = {'basic': {'total': 20, 'items': [], 'feedback': '', 'usedMetadata': []}, 'aligned': {'total': 25, 'items': [], 'feedback': '', 'usedMetadata': ['n1']}}
        (self.prerun / 'essay-1.json').write_text(json.dumps({'results': {'1': res, '2': res}, 'summary': {'n': 2}}))
        with patch.object(appmod, 'PRERUN_RESULTS', self.prerun):
            d = self.client.post('/api/assignments/essay-1/grade', json={'all': True, 'replay': True}).json
        self.assertEqual(d['mode'], 'replay')
        self.assertEqual(d['results']['1']['mode'], 'replay')
        rows = self.client.get('/api/assignments/essay-1/submissions').json
        self.assertEqual(rows[0]['ai']['aligned']['total'], 25)
        self.assertIsNone(rows[2]['ai'])
        self.assertEqual(self.client.get('/api/assignments/essay-1/results').json['1']['aligned']['usedMetadata'], ['n1'])
        self.assertEqual(self.client.get('/api/course').json['assignments'][0]['graded'], 2)

    def test_committed_prerun_results_match_test_split(self):
        p = appmod.PRERUN_RESULTS / 'essay-1.json'
        self.assertTrue(p.exists())
        d = json.loads(p.read_text())
        real_split = json.loads((Path(__file__).with_name('split.json')).read_text())
        self.assertEqual(sorted(int(k) for k in d['results']), sorted(real_split['test']))
        self.assertTrue(all('error' not in r['basic'] and 'error' not in r['aligned'] for r in d['results'].values()))


class UploadTests(Base):
    """Live calibration: zip parsing and the endpoint, with the grader and the pipeline's model call mocked."""

    def make_zip(self, rows, essays, folder=''):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            if rows is not None:
                z.writestr(folder + 'scores.csv', rows)
            for sid, text in essays.items():
                z.writestr(f'{folder}essays/{sid}.txt', text)
        return buf.getvalue()

    def header(self, two_raters=True):
        return 'id,' + (','.join(f'c_{c}' for c in CIDS) + ',' + ','.join(f'm_{c}' for c in CIDS) if two_raters else ','.join(CIDS))

    def test_parse_two_raters_and_single(self):
        rows = self.header() + '\n7,' + ','.join(['3'] * 10) + ',' + ','.join(['2'] * 10) + '\n'
        essays, humans = appmod.parse_upload(self.make_zip(rows, {'7': 'An essay.'}), RUBRIC)
        self.assertEqual(essays, {'7': 'An essay.'})
        self.assertEqual(humans['7']['totals'], {'c': 30, 'm': 20, 'mean': 25.0})
        rows = self.header(False) + '\n8,' + ','.join(['4'] * 10) + '\n'
        essays, humans = appmod.parse_upload(self.make_zip(rows, {'8': 'x'}, folder='past/'), RUBRIC)
        self.assertEqual(humans['8']['c'], humans['8']['m'])

    def test_parse_errors(self):
        with self.assertRaisesRegex(ValueError, 'zip'):
            appmod.parse_upload(b'not a zip', RUBRIC)
        with self.assertRaisesRegex(ValueError, 'scores.csv'):
            appmod.parse_upload(self.make_zip(None, {'1': 'x'}), RUBRIC)
        rows = self.header() + '\n7,' + ','.join(['3'] * 20) + '\n'
        with self.assertRaisesRegex(ValueError, 'missing'):
            appmod.parse_upload(self.make_zip(rows, {}), RUBRIC)
        rows = self.header() + '\n7,' + ','.join(['9'] * 20) + '\n'
        with self.assertRaisesRegex(ValueError, 'out of range'):
            appmod.parse_upload(self.make_zip(rows, {'7': 'x'}), RUBRIC)
        with self.assertRaisesRegex(ValueError, 'thesis'):
            appmod.parse_upload(self.make_zip('id,prompt\n7,3\n', {'7': 'x'}), RUBRIC)

    def test_live_endpoint_requires_key(self):
        r = self.client.post('/api/assignments/essay-1/calibrate', data={'file': (io.BytesIO(b'x'), 'u.zip')}, content_type='multipart/form-data')
        self.assertEqual(r.status_code, 503)

    @patch.dict('os.environ', WITH_KEY)
    def test_live_endpoint_bad_zip_is_400(self):
        r = self.client.post('/api/assignments/essay-1/calibrate', data={'file': (io.BytesIO(b'x'), 'u.zip')}, content_type='multipart/form-data')
        self.assertEqual(r.status_code, 400)

    @patch.dict('os.environ', WITH_KEY)
    def test_live_endpoint_end_to_end_mocked(self):
        import calibrate
        rows = self.header() + '\n' + '\n'.join(f'{i},' + ','.join(['2'] * 20) for i in range(1, 7)) + '\n'
        essays = {str(i): f'Essay number {i}. Self-driving cars are debated. ' * 5 for i in range(1, 7)}
        def fake_grade(ctx, text, md):
            return {'items': [{'id': c, 'score': 3, 'explanation': 'lenient'} for c in CIDS], 'feedback': 'f', 'usedMetadata': [], 'total': 30}
        def fake_model(system, payload, label):
            return {'note': f'{label}: raters gave 2.', 'evidence': 'all 2s', 'anchors': [{'writer': 1, 'level': 2, 'quote': 'Essay number 1.', 'comment': 'c'}]}
        with patch.object(appmod, 'safe_grade', side_effect=fake_grade), patch.object(calibrate, 'call_model', side_effect=fake_model), \
             patch.object(appmod, 'HERE', Path(self.tmp.name) / 'backend'):
            (Path(self.tmp.name) / 'backend').mkdir()
            r = self.client.post('/api/assignments/essay-1/calibrate', data={'file': (io.BytesIO(self.make_zip(rows, essays)), 'u.zip')}, content_type='multipart/form-data')
        self.assertEqual(r.status_code, 200, r.json)
        md = r.json['metadata']
        self.assertEqual(r.json['mode'], 'live')
        self.assertTrue(any(n['id'] == 'norms-1' for n in md['notes']))
        self.assertEqual(len(md['notes']), 5)  # norms + 4 targets
        self.assertTrue(all(a['excerpt'] == 'Essay number 1.' for a in md['anchors']))
        self.assertTrue(self.client.get('/api/assignments/essay-1').json['hasMetadata'])
        self.assertEqual(appmod.grader_metadata('essay-1')[-1]['anchor']['excerpt'], 'Essay number 1.')


if __name__ == '__main__':
    unittest.main()
