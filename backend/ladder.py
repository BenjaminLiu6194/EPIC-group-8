"""Run the whole alignment ladder for one assignment, unattended.

    python backend/ladder.py saq-1 saq-2 ...

The design follows the split: with three training chunks (the essay) it is baseline chunk 1 -> generate ->
both chunk 2 -> revise -> both chunk 3 -> freeze -> test. With one training chunk (the short answers, by
decision on 2026-12-02) it is baseline on the whole training set -> generate -> freeze -> test, which is how
a course would actually calibrate on last semester's class.

Writes data/runs/<aid>-*/, backend/metadata/<aid>.json and backend/results/<aid>.json for the demo replay.
Safe to rerun: grading steps resume, and a finished test run is never repeated.
"""
import json, shutil, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app  # noqa: E402
import calibrate  # noqa: E402
import experiment  # noqa: E402

ROOT = Path(__file__).resolve().parent
RUNS = ROOT.parent / 'data' / 'runs'


def grade(aid, name, chunk=None, test=False, metadata=None, both=False, workers=4):
    args = ['grade', '--assignment', aid, '--name', name, '--workers', str(workers)]
    args += ['--test'] if test else ['--chunk', str(chunk)]
    if metadata:
        args += ['--metadata', str(metadata)]
    if both:
        args.append('--both')
    experiment.main(args)
    return RUNS / name


def results_file(aid, run_dir):
    payload = json.loads((run_dir / 'results.json').read_text())
    for grader in ('basic', 'aligned'):
        mx = experiment.compute_metrics(payload, grader)
        (run_dir / f'metrics-{grader}.json').write_text(json.dumps(mx, indent=1))
    mb = json.loads((run_dir / 'metrics-basic.json').read_text()); mp = json.loads((run_dir / 'metrics-aligned.json').read_text())
    pick = lambda m: {'mae': m['total']['vsEach']['mae'], 'signed': m['total']['vsEach']['signed'], 'qwk': m['total']['vsEach']['qwk'],
                      'spearman': m['total']['vsEach']['spearman'], 'ci95': m['total']['bootstrap95'],
                      'vsMean': {'mae': m['total']['vsMean']['mae'], 'qwk': m['total']['vsMean']['qwk'], 'spearman': m['total']['vsMean']['spearman']}}
    out = {'assignment': aid, 'source': f'{run_dir} (ladder, {time.strftime("%Y-%m-%d")})', 'config': payload['config'],
           'summary': {'n': mb['n'], 'basic': pick(mb), 'aligned': pick(mp),
                       'humanHuman': {'mae': mb['total']['humanHuman']['mae'], 'qwk': mb['total']['humanHuman']['qwk'], 'spearman': mb['total']['humanHuman']['spearman']}},
           'results': {sid: {'basic': r['basic'], 'aligned': r['aligned'], 'gradedAt': payload['config']['date'], 'mode': 'replay', 'metadataUsed': True}
                       for sid, r in payload['results'].items()}}
    (ROOT / 'results').mkdir(exist_ok=True)
    (ROOT / 'results' / f'{aid}.json').write_text(json.dumps(app.no_nan(out), indent=1))


def ladder(aid):
    import datasets
    md = ROOT / 'metadata' / f'{aid}.json'
    md1 = ROOT / 'metadata' / f'{aid}-round1.json'
    final = RUNS / f'{aid}-final-test'
    if (final / 'results.json').exists() and (ROOT / 'results' / f'{aid}.json').exists():
        print(f'[{aid}] test run already exists, skipping'); return
    t0 = time.time()
    asg = experiment.assignment(aid)
    n_chunks = len(datasets.split(asg)['train']['chunks'])
    if n_chunks == 1:
        print(f'\n===== {aid}: baseline on the training set =====', flush=True)
        base = grade(aid, f'{aid}-train-baseline', chunk=1)
        print(f'===== {aid}: generate metadata (one round, all questions eligible) =====', flush=True)
        calibrate.generate(str(base), str(md), 'basic', 20, 0.05, 5, False, assignment=asg)
        print(f'===== {aid}: frozen; final test =====', flush=True)
        test = grade(aid, f'{aid}-final-test', test=True, metadata=md, both=True)
        results_file(aid, test)
        print(f'===== {aid}: done in {(time.time() - t0) / 60:.1f} min =====', flush=True)
        return
    print(f'\n===== {aid}: baseline on chunk 1 =====', flush=True)
    base = grade(aid, f'{aid}-baseline-chunk1', chunk=1)
    print(f'===== {aid}: generate round-1 metadata =====', flush=True)
    calibrate.generate(str(base), str(md), 'basic', 4, 0.05, 5, False, assignment=experiment.assignment(aid))
    shutil.copy(md, md1)
    print(f'===== {aid}: check round 1 on chunk 2 =====', flush=True)
    r1 = grade(aid, f'{aid}-round1-chunk2', chunk=2, metadata=md, both=True)
    print(f'===== {aid}: revise on chunk 2 =====', flush=True)
    calibrate.revise(str(r1), str(md), str(md), 4, 0.05, 5, False, assignment=experiment.assignment(aid))
    print(f'===== {aid}: check round 2 on chunk 3 =====', flush=True)
    grade(aid, f'{aid}-round2-chunk3', chunk=3, metadata=md, both=True)
    print(f'===== {aid}: frozen; final test =====', flush=True)
    test = grade(aid, f'{aid}-final-test', test=True, metadata=md, both=True)
    results_file(aid, test)
    print(f'===== {aid}: done in {(time.time() - t0) / 60:.1f} min =====', flush=True)


if __name__ == '__main__':
    for aid in sys.argv[1:]:
        ladder(aid)
