"""ArgRewrite V.2 loader and split generator.

Reads essays, two-rater scores, and expert feedback from data/argrewrite/ (gitignored,
see README "Datasets"). Also generates the seeded writer-level split and the roster of
fake student names.

    python backend/argrewrite.py split --seed 17200   # writes backend/split.json, roster into course.json
    python backend/argrewrite.py show 42              # prints one writer's draft 1 record
    python backend/argrewrite.py summary              # dataset sanity check
    python backend/argrewrite.py export-upload --chunks 1 --out data/uploads/chunk1.zip
                                                      # zip of past graded work for the Calibrate tab's live mode

Essays are real student writing. Keep them out of git, slides, and shared docs.
"""
import argparse, json, random, re, sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / 'data' / 'argrewrite'
SPLIT_PATH = ROOT / 'split.json'
COURSE_PATH = ROOT / 'course.json'

# Criterion id used in course.json -> column suffix in scores.xlsx
COLUMNS = {'prompt': 'prompt', 'thesis': 'thesis', 'claims': 'claim', 'evidence': 'evi', 'reasoning': 'reas',
           'organization': 'org', 'rebuttal': 'reb', 'precision': 'prec', 'fluency': 'flu', 'conventions': 'conv'}
RATERS = ('c', 'm')


def available():
    return (DATA / 'essays' / 'Draft1').is_dir() and (DATA / 'meta-data' / 'Scores' / 'scores.xlsx').exists()


@lru_cache(maxsize=1)
def load_scores():
    """{writer: {draft: {'essayId': int, 'c': {criterion: score}, 'm': {...}}}}"""
    import openpyxl
    wb = openpyxl.load_workbook(DATA / 'meta-data' / 'Scores' / 'scores.xlsx', read_only=True, data_only=True)
    rows = list(wb['all'].iter_rows(values_only=True))
    header = rows[0]
    out, writer = {}, None
    for row in rows[1:]:
        rec = dict(zip(header, row))
        if rec['writer'] is not None:          # the sheet only fills the writer cell on the first draft row
            writer = int(rec['writer'])
        draft = int(rec['draft'])
        entry = {'essayId': int(rec['essay'])}
        for rater in RATERS:
            entry[rater] = {cid: int(rec[f'{rater}_{col}']) for cid, col in COLUMNS.items()}
        out.setdefault(writer, {})[draft] = entry
    return out


def writers():
    return sorted(load_scores())


def essay_text(writer, draft=1):
    """Drafts 1 and 2 are named draft<N>_2018argrewrite_<writer>.txt; draft 3 files lack the draft prefix."""
    folder = DATA / 'essays' / f'Draft{draft}'
    for name in (f'draft{draft}_2018argrewrite_{writer}.txt', f'2018argrewrite_{writer}.txt'):
        path = folder / name
        if path.exists():
            return path.read_text(encoding='utf-8', errors='replace').strip()
    raise FileNotFoundError(folder / f'draft{draft}_2018argrewrite_{writer}.txt')


def feedback(writer):
    """Expert feedback on draft 1 as {'strengths': [...], 'improvements': [...]}, or None if missing."""
    path = DATA / 'meta-data' / 'ExpertFeedback' / f'feedback_{writer}.docx'
    if not path.exists():
        return None
    import docx
    out, section = {'strengths': [], 'improvements': []}, None
    for para in docx.Document(path).paragraphs:
        text = para.text.strip()
        if not text or text.startswith('Thank you') or set(text) <= set('*'):
            continue
        low = text.lower()
        if low.startswith('the strengths'):
            section = 'strengths'; continue
        if low.startswith('areas to improve'):
            section = 'improvements'; continue
        if section:
            out[section].append(text)
    return out


def human_scores(writer, draft=1):
    """Per-rater, mean, and total scores for one draft."""
    rec = load_scores()[writer][draft]
    mean = {cid: (rec['c'][cid] + rec['m'][cid]) / 2 for cid in COLUMNS}
    return {
        'c': rec['c'], 'm': rec['m'], 'mean': mean,
        'totals': {'c': sum(rec['c'].values()), 'm': sum(rec['m'].values()), 'mean': sum(mean.values())},
    }


def submission(writer, draft=1, with_feedback=True):
    return {
        'writer': writer, 'draft': draft, 'essayId': load_scores()[writer][draft]['essayId'],
        'text': essay_text(writer, draft), 'human': human_scores(writer, draft),
        'feedback': feedback(writer) if with_feedback and draft == 1 else None,
    }


# ---------------------------------------------------------------- split and roster

FIRST = ['Amara', 'Benedikt', 'Chioma', 'Dmitri', 'Elif', 'Farid', 'Grainne', 'Hiroshi', 'Ines', 'Jovan', 'Kalinda',
         'Leandro', 'Maeve', 'Nikhil', 'Oluwaseun', 'Priya', 'Quentin', 'Rosalind', 'Soren', 'Tomasz', 'Ulla',
         'Vikram', 'Wen', 'Ximena', 'Yusuf', 'Zofia', 'Anouk', 'Bashir', 'Catalina', 'Desmond', 'Esperanza',
         'Finnian', 'Gudrun', 'Hamza', 'Isolde', 'Jiro', 'Kwame', 'Lucia', 'Mateus', 'Noor', 'Orla', 'Pavel',
         'Rhiannon', 'Sunniva', 'Tariq', 'Ursula', 'Valentin', 'Wanjiru', 'Yara', 'Zubair']
LAST = ['Achterberg', 'Bankole', 'Castellanos', 'Dragomir', 'Eriksen', 'Fontaine', 'Gallagher', 'Haddad', 'Ivashko',
        'Jankowski', 'Kimathi', 'Lindgren', 'Marchetti', 'Nakamura', 'Okafor', 'Petrova', 'Quiroga', 'Rasmussen',
        'Sandoval', 'Takahashi', 'Uzun', 'Varga', 'Whitcombe', 'Yilmaz', 'Zielinski', 'Abernathy', 'Brankovic',
        'Carvalho', 'Delacroix', 'Espinoza', 'Ferreira', 'Grigoryan', 'Holmqvist', 'Iqbal', 'Jovanovic', 'Kaur',
        'Lefebvre', 'Mensah', 'Novak', 'Oyelaran', 'Pacheco', 'Rahimi', 'Sorensen', 'Tanaka', 'Umeh', 'Villanueva',
        'Wojcik', 'Xu', 'Yamamoto', 'Zahra']


def roster_names(ids, seed):
    """Deterministic, unique fake name per writer id. Names are fiction and carry no information."""
    rng = random.Random(seed)
    pairs = [(f, l) for f in FIRST for l in LAST]
    rng.shuffle(pairs)
    return {str(w): f'{f} {l}' for w, (f, l) in zip(sorted(ids), pairs)}


def make_split(seed, test_fraction=0.2, chunks=3):
    ids = writers()
    rng = random.Random(seed)
    shuffled = ids[:]
    rng.shuffle(shuffled)
    n_test = round(len(ids) * test_fraction)
    test, train = sorted(shuffled[:n_test]), shuffled[n_test:]
    size, rem = divmod(len(train), chunks)
    parts, start = [], 0
    for i in range(chunks):
        end = start + size + (1 if i < rem else 0)
        parts.append(sorted(train[start:end])); start = end
    return {'dataset': 'argrewrite-v2', 'seed': seed, 'testFraction': test_fraction, 'writers': len(ids),
            'train': {'chunks': parts, 'all': sorted(train)}, 'test': test}


def load_split():
    return json.loads(SPLIT_PATH.read_text()) if SPLIT_PATH.exists() else None


def write_split(seed, force=False):
    if SPLIT_PATH.exists() and not force:
        sys.exit(f'{SPLIT_PATH} exists. Pass --force to regenerate (this changes which writers are held out).')
    split = make_split(seed)
    SPLIT_PATH.write_text(json.dumps(split, indent=1) + '\n')
    course = json.loads(COURSE_PATH.read_text())
    course['roster'] = roster_names(writers(), seed)
    COURSE_PATH.write_text(json.dumps(course, indent=2, ensure_ascii=False) + '\n')
    return split


# ---------------------------------------------------------------- upload format

def export_upload(chunks, out, draft=1):
    """Write a zip in the Calibrate upload format: scores.csv (id, c_<criterion>, m_<criterion>) and essays/<id>.txt.
    Contains real student writing: keep it under data/ (gitignored)."""
    import csv, io, zipfile
    split = load_split()
    ids = sorted(w for c in chunks for w in split['train']['chunks'][c - 1])
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(['id'] + [f'c_{cid}' for cid in COLUMNS] + [f'm_{cid}' for cid in COLUMNS])
    for w in ids:
        h = human_scores(w, draft)
        wr.writerow([w] + [h['c'][cid] for cid in COLUMNS] + [h['m'][cid] for cid in COLUMNS])
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('scores.csv', buf.getvalue())
        for w in ids:
            z.writestr(f'essays/{w}.txt', essay_text(w, draft))
    return ids


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('split'); s.add_argument('--seed', type=int, required=True); s.add_argument('--force', action='store_true')
    s = sub.add_parser('show'); s.add_argument('writer', type=int); s.add_argument('--draft', type=int, default=1)
    sub.add_parser('summary')
    e = sub.add_parser('export-upload'); e.add_argument('--chunks', type=int, nargs='+', required=True); e.add_argument('--out', required=True); e.add_argument('--draft', type=int, default=1)
    a = ap.parse_args(argv)
    if not available():
        sys.exit(f'ArgRewrite not found under {DATA}. See README "Datasets".')
    if a.cmd == 'split':
        split = write_split(a.seed, a.force)
        print(f'seed {split["seed"]}: train {len(split["train"]["all"])} in chunks {[len(c) for c in split["train"]["chunks"]]}, test {len(split["test"])}')
        print(f'wrote {SPLIT_PATH.name} and roster into {COURSE_PATH.name}')
    elif a.cmd == 'show':
        rec = submission(a.writer, a.draft)
        rec['text'] = rec['text'][:300] + ('...' if len(rec['text']) > 300 else '')
        print(json.dumps(rec, indent=1))
    elif a.cmd == 'export-upload':
        ids = export_upload(a.chunks, a.out, a.draft)
        print(f'wrote {a.out}: {len(ids)} essays with two-rater scores')
    elif a.cmd == 'summary':
        ids = writers(); scores = load_scores()
        drafts = sorted({d for w in scores for d in scores[w]})
        fb = sum(1 for w in ids if (DATA / 'meta-data' / 'ExpertFeedback' / f'feedback_{w}.docx').exists())
        print(f'{len(ids)} writers, drafts {drafts}, {fb} feedback files')
        for cid in COLUMNS:
            c = [scores[w][1]['c'][cid] for w in ids]; m = [scores[w][1]['m'][cid] for w in ids]
            agree = sum(x == y for x, y in zip(c, m)) / len(ids)
            print(f'  {cid:13s} draft1 mean c {sum(c)/len(c):.2f} m {sum(m)/len(m):.2f} exact agreement {agree:.0%}')


if __name__ == '__main__':
    main()
