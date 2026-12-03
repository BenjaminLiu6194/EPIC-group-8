"""Dataset adapters: one interface over ArgRewrite (essays) and Mohler (short answers).

An assignment in course.json names its source, e.g. {"dataset": "argrewrite", "draft": 1} or
{"dataset": "mohler", "homework": 1}. Everything in app.py, experiment.py and calibrate.py goes
through these functions, so adding a dataset means adding an adapter here.

Interface, all keyed by the assignment dict `a`:
    available(a)            -> bool, data on disk
    split(a)                -> {'train': {'chunks': [[sid, ...], ...], 'all': [...]}, 'test': [sid, ...]} or None
    submission(a, sid)      -> {'id', 'text', 'human': {c, m, mean, totals}, 'feedback'} or None
    text(a, sid)            -> the submission text (for anchors)
    name(a, sid)            -> fake roster name
    rubric(a)               -> rubric list (course.json's, or generated for Mohler)
"""
import json
from pathlib import Path

import argrewrite
import mohler

ROOT = Path(__file__).resolve().parent


def _course():
    return json.loads((ROOT / 'course.json').read_text())


def kind(a):
    return (a.get('source') or {}).get('dataset', 'argrewrite')


# ------------------------------------------------------------------ argrewrite

def _ar_available(a):
    return argrewrite.available() and argrewrite.load_split() is not None


def _ar_split(a):
    s = argrewrite.load_split()
    if not s:
        return None
    return {'train': {'chunks': [[str(w) for w in c] for c in s['train']['chunks']], 'all': [str(w) for w in s['train']['all']]},
            'test': [str(w) for w in s['test']]}


def _ar_draft(a):
    """An explicit top-level 'draft' (set by the experiment runner's --draft) wins over the assignment's source default."""
    return a.get('draft') or (a.get('source') or {}).get('draft', 1)


def _ar_submission(a, sid):
    if not str(sid).isdigit():
        return None
    sub = argrewrite.submission(int(sid), _ar_draft(a))
    return {'id': str(sid), 'text': sub['text'], 'human': sub['human'], 'feedback': sub['feedback']}


def _ar_text(a, sid):
    return argrewrite.essay_text(int(sid), _ar_draft(a))


def _ar_name(a, sid):
    return _course().get('roster', {}).get(str(sid), f'Student {sid}')


# ------------------------------------------------------------------ mohler

def _mo_hw(a):
    return int(a['source']['homework'])


def _mo_available(a):
    return mohler.available() and mohler.load_split() is not None


def _mo_split(a):
    s = mohler.load_split()
    if not s:
        return None
    h = s['homeworks'][str(_mo_hw(a))]
    return {'train': h['train'], 'test': h['test']}


def _mo_submission(a, sid):
    try:
        hw, student = mohler.parse_id(sid)
    except ValueError:
        return None
    if hw != _mo_hw(a) or student not in mohler.students(hw):
        return None
    return mohler.submission(hw, student)


def _mo_text(a, sid):
    hw, student = mohler.parse_id(sid)
    return mohler.submission(hw, student)['text']


def _mo_name(a, sid):
    return _course().get('rosters', {}).get(f'mohler-{_mo_hw(a)}', {}).get(str(sid), f'Student {sid}')


ADAPTERS = {
    'argrewrite': {'available': _ar_available, 'split': _ar_split, 'submission': _ar_submission, 'text': _ar_text, 'name': _ar_name,
                   'rubric': lambda a: a['rubric']},
    'mohler': {'available': _mo_available, 'split': _mo_split, 'submission': _mo_submission, 'text': _mo_text, 'name': _mo_name,
               'rubric': lambda a: a.get('rubric') or mohler.rubric(_mo_hw(a))},
}


def _f(a, fn):
    return ADAPTERS[kind(a)][fn]


def available(a): return _f(a, 'available')(a)
def split(a): return _f(a, 'split')(a)
def submission(a, sid): return _f(a, 'submission')(a, sid)
def text(a, sid): return _f(a, 'text')(a, sid)
def name(a, sid): return _f(a, 'name')(a, sid)
def rubric(a): return _f(a, 'rubric')(a)


def unit(a):
    """What one submission is called in the UI: 'essay' or 'homework'."""
    return 'essay' if kind(a) == 'argrewrite' else 'homework'


def with_rubric(a):
    """Assignment dict with its rubric filled in (Mohler rubrics are generated from the data) and its unit name."""
    out = dict(a)
    out['unit'] = unit(a)
    try:
        out['rubric'] = rubric(a)
    except Exception:  # data missing: keep whatever course.json has
        out['rubric'] = a.get('rubric', [])
    return out


def download_hint(a):
    if kind(a) == 'mohler':
        return ('Mohler short-answer data not found under data/mohler/. See README "Datasets" to download it, '
                'then run: python backend/mohler.py split --seed 17200')
    return ('ArgRewrite data not found under data/argrewrite/. See README "Datasets" to download it, '
            'then run: python backend/argrewrite.py split --seed 17200')
