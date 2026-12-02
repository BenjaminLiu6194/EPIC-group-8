"""Mohler et al. 2011 short-answer loader (UNT Computer Science Short Answer Dataset v2.0).

Ten homework assignments from an introductory CS course, 4 to 7 short-answer questions each, 24 to 31
students per homework, each answer graded 0 to 5 by two graders (the course TA, column "other", and
Michael Mohler, column "me"). Lives under data/mohler/ (gitignored); see README "Datasets".

Within one homework the z-th line of every question file is the same student (counts match across the
homework's questions), so a submission is one student's answers to all of that homework's questions.
Exams 11 and 12 (0 to 10 scale, fractional grades) and the questions the authors flagged with # are excluded.

    python backend/mohler.py split --seed 17200    # writes backend/split-mohler.json (20% test, one training set) and the rosters
    python backend/mohler.py summary
    python backend/mohler.py show 1 0              # homework 1, student 0
"""
import argparse, json, random, sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / 'data' / 'mohler' / 'data'
SPLIT_PATH = ROOT / 'split-mohler.json'
COURSE_PATH = ROOT / 'course.json'
HOMEWORKS = list(range(1, 11))


def available():
    return (DATA / 'docs' / 'files').exists() and (DATA / 'raw' / 'questions').exists()


def _lines(path):
    return [l.rstrip('\n') for l in path.read_text(encoding='utf-8', errors='replace').splitlines() if l.strip()]


def _repair(text):
    """Some files hold UTF-8 that was re-encoded through cp1252 (smart quotes appear as 'â€™'). Undo that."""
    if 'â€' in text or 'Ã' in text:
        try:
            return text.encode('cp1252').decode('utf-8')
        except (UnicodeEncodeError, UnicodeDecodeError):
            return text
    return text


def _strip_id(line):
    """Lines look like '1.1 text'. Return (id, text)."""
    qid, _, text = line.partition(' ')
    return qid, _repair(text.strip().replace('<br><br>', '\n').replace('<br>', '\n'))


@lru_cache(maxsize=1)
def questions():
    """{qid: {'homework': int, 'number': int, 'question': str, 'reference': str}} for the usable questions."""
    usable = [l.strip() for l in _lines(DATA / 'docs' / 'files') if not l.startswith('#')]
    qtext = dict(_strip_id(l) for l in _lines(DATA / 'raw' / 'questions'))
    atext = dict(_strip_id(l) for l in _lines(DATA / 'raw' / 'answers'))
    out = {}
    for qid in usable:
        hw, num = qid.split('.')
        if int(hw) not in HOMEWORKS:
            continue
        out[qid] = {'homework': int(hw), 'number': int(num), 'question': qtext[qid], 'reference': atext[qid]}
    return out


def homework_questions(hw):
    return [qid for qid, q in questions().items() if q['homework'] == hw]


@lru_cache(maxsize=None)
def answers(qid):
    """Student answers for one question, in file order: [{'text', 'c', 'm'}]. c = TA ('other'), m = Mohler ('me')."""
    raw = [_strip_id(l)[1] for l in _lines(DATA / 'raw' / qid)]
    c = [int(float(v)) for v in _lines(DATA / 'scores' / qid / 'other')]
    m = [int(float(v)) for v in _lines(DATA / 'scores' / qid / 'me')]
    assert len(raw) == len(c) == len(m), f'{qid}: {len(raw)} answers, {len(c)}/{len(m)} scores'
    return [{'text': t, 'c': ci, 'm': mi} for t, ci, mi in zip(raw, c, m)]


def students(hw):
    """Student indices for one homework (0-based line index)."""
    qids = homework_questions(hw)
    counts = {len(answers(q)) for q in qids}
    assert len(counts) == 1, f'homework {hw}: answer counts differ across questions {counts}'
    return list(range(counts.pop()))


def rubric(hw):
    """One rubric item per question: 0 to 5, with the question and the instructor's reference answer."""
    return [{'id': f'q{qid}', 'label': f'Q{questions()[qid]["number"]}', 'min': 0, 'max': 5,
             'question': questions()[qid]['question'], 'reference': questions()[qid]['reference']}
            for qid in homework_questions(hw)]


def submission(hw, student):
    """One student's homework: concatenated labeled answers plus both graders' per-question scores."""
    qids = homework_questions(hw)
    parts, c, m = [], {}, {}
    for qid in qids:
        a = answers(qid)[student]
        parts.append(f'Q{questions()[qid]["number"]}: {a["text"]}')
        c[f'q{qid}'], m[f'q{qid}'] = a['c'], a['m']
    mean = {k: (c[k] + m[k]) / 2 for k in c}
    return {'id': f'{hw}-{student}', 'homework': hw, 'student': student, 'text': '\n\n'.join(parts),
            'human': {'c': c, 'm': m, 'mean': mean, 'totals': {'c': sum(c.values()), 'm': sum(m.values()), 'mean': sum(mean.values())}},
            'feedback': None}


def parse_id(sid):
    hw, student = str(sid).split('-')
    return int(hw), int(student)


# ------------------------------------------------------------------ split and roster

def make_split(seed, test_fraction=0.2, chunks=1):
    """Per homework: hold out test_fraction of students; the rest is one training set (chunks=1 by decision on 2026-12-02:
    with ~30 students per homework, rounds would rest on 8 answers per question). Ids are 'hw-student'."""
    rng = random.Random(seed)
    out = {'dataset': 'mohler', 'seed': seed, 'testFraction': test_fraction, 'homeworks': {}}
    for hw in HOMEWORKS:
        ids = students(hw)
        rng.shuffle(ids)
        n_test = max(1, round(len(ids) * test_fraction))
        test, train = sorted(ids[:n_test]), ids[n_test:]
        size, rem = divmod(len(train), chunks)
        parts, start = [], 0
        for i in range(chunks):
            end = start + size + (1 if i < rem else 0)
            parts.append(sorted(train[start:end])); start = end
        out['homeworks'][str(hw)] = {'questions': homework_questions(hw), 'students': len(ids),
                                     'train': {'chunks': [[f'{hw}-{s}' for s in p] for p in parts], 'all': [f'{hw}-{s}' for s in sorted(train)]},
                                     'test': [f'{hw}-{s}' for s in test]}
    return out


def load_split():
    return json.loads(SPLIT_PATH.read_text()) if SPLIT_PATH.exists() else None


def write_split(seed, force=False):
    import argrewrite
    if SPLIT_PATH.exists() and not force:
        sys.exit(f'{SPLIT_PATH} exists. Pass --force to regenerate (this changes which students are held out).')
    split = make_split(seed)
    SPLIT_PATH.write_text(json.dumps(split, indent=1) + '\n')
    course = json.loads(COURSE_PATH.read_text())
    roster = course.setdefault('rosters', {})
    for hw in HOMEWORKS:
        names = argrewrite.roster_names(students(hw), seed + hw)
        roster[f'mohler-{hw}'] = {f'{hw}-{s}': n for s, n in names.items()}
    COURSE_PATH.write_text(json.dumps(course, indent=2, ensure_ascii=False) + '\n')
    return split


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('split'); s.add_argument('--seed', type=int, required=True); s.add_argument('--force', action='store_true')
    s = sub.add_parser('show'); s.add_argument('homework', type=int); s.add_argument('student', type=int)
    sub.add_parser('summary')
    a = ap.parse_args(argv)
    if not available():
        sys.exit(f'Mohler data not found under {DATA}. See README "Datasets".')
    if a.cmd == 'split':
        split = write_split(a.seed, a.force)
        for hw, h in split['homeworks'].items():
            print(f'homework {hw}: {len(h["questions"])} questions, {h["students"]} students, chunks {[len(c) for c in h["train"]["chunks"]]}, test {len(h["test"])}')
        print(f'wrote {SPLIT_PATH.name} and rosters into {COURSE_PATH.name}')
    elif a.cmd == 'show':
        print(json.dumps(submission(a.homework, a.student), indent=1))
    elif a.cmd == 'summary':
        total_q = total_a = agree = 0
        for hw in HOMEWORKS:
            qids = homework_questions(hw); n = len(students(hw))
            cs = [x['c'] for q in qids for x in answers(q)]; ms = [x['m'] for q in qids for x in answers(q)]
            ex = sum(c == m for c, m in zip(cs, ms)) / len(cs)
            print(f'homework {hw:>2}: {len(qids)} questions x {n} students = {len(cs):3d} answers; mean TA {sum(cs)/len(cs):.2f}, Mohler {sum(ms)/len(ms):.2f}; exact agreement {ex:.0%}')
            total_q += len(qids); total_a += len(cs); agree += sum(c == m for c, m in zip(cs, ms))
        print(f'total: {total_q} questions, {total_a} answers, exact grader agreement {agree/total_a:.0%}')


if __name__ == '__main__':
    main()
