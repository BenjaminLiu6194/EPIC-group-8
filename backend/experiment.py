"""Run and score grading experiments on ArgRewrite (see experiments.md).

    python backend/experiment.py grade --chunk 1 --name baseline-chunk1                      # essay-1 by default
    python backend/experiment.py grade --assignment saq-1 --chunk 1 --name saq1-baseline-chunk1
    python backend/experiment.py grade --chunk 2 --name aligned-chunk2 --metadata backend/metadata/essay-1.json
    python backend/experiment.py grade --test --name final --metadata backend/metadata/essay-1.json --both
    python backend/experiment.py metrics data/runs/baseline-chunk1
    python backend/experiment.py disagreements data/runs/baseline-chunk1 [--top 5]

Raw outputs go to data/runs/<name>/ (gitignored). Only numbers and conclusions go into experiments.md.
Metrics are pure Python so no extra dependencies: quadratic weighted kappa, Spearman rho, signed and
absolute error, exact match, bootstrap CIs over writers.
"""
import argparse, json, math, random, statistics as st, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import argrewrite  # noqa: E402
import datasets  # noqa: E402

ROOT = Path(__file__).resolve().parent
RUNS = ROOT.parent / 'data' / 'runs'
ASSIGNMENT_ID = 'essay-1'


def assignment(aid=None):
    course = json.loads((ROOT / 'course.json').read_text())
    return datasets.with_rubric(next(a for a in course['assignments'] if a['id'] == (aid or ASSIGNMENT_ID)))


def load_metadata(path, a=None):
    import app
    raw = json.loads(Path(path).read_text())
    resolved = app.resolve_anchors(raw, a)
    entries = [{'id': n['id'], 'criterion': n.get('criterion'), 'note': n['note']} for n in resolved['notes']]
    entries += [{'id': x['id'], 'criterion': x.get('criterion'), 'anchor': {'humanScore': x['score'], 'excerpt': x['excerpt'], 'comment': x.get('comment', '')}}
                for x in resolved['anchors']]
    entries += [{'id': e['id'], 'criterion': e.get('criterion'), 'referenceEdit': e['text']} for e in resolved.get('referenceEdits', [])]
    return entries


# ------------------------------------------------------------------ grading

def graded(app, ctx, text, metadata):
    """Like app.safe_grade but keeps the exception type and message so transient API errors are diagnosable."""
    try:
        return app.grade(ctx, text, metadata)
    except Exception as e:  # noqa: BLE001
        return {'error': f'{type(e).__name__}: {str(e)[:300]}'}


def grade_writers(writers, draft, metadata, both, workers, out_dir, model_label, chunks=None, metadata_path=None, a=None):
    import app
    a = a or assignment()
    ctx = {'prompt': a['prompt'], 'reference': a.get('reference', []), 'rubric': a['rubric']}
    results_path = out_dir / 'results.json'
    done = json.loads(results_path.read_text())['results'] if results_path.exists() else {}

    def one(w):
        needed = ['basic', 'aligned'] if both else (['aligned'] if metadata else ['basic'])
        prev = done.get(str(w), {})
        if all(k in prev and 'error' not in prev[k] for k in needed):
            return str(w), prev
        sub = datasets.submission(dict(a, draft=draft) if datasets.kind(a) == 'argrewrite' else a, str(w))
        assert sub, f'no submission {w} for {a["id"]}'
        rec = {'human': sub['human']}
        t0 = time.time()
        if both or not metadata:
            rec['basic'] = graded(app, ctx, sub['text'], None)
        if metadata:
            rec['aligned'] = graded(app, ctx, sub['text'], metadata)
        rec['seconds'] = round(time.time() - t0, 1)
        print(f'  writer {w}: {rec.get("basic", {}).get("total", "-")} / {rec.get("aligned", {}).get("total", "-")} vs human {sub["human"]["totals"]["mean"]} ({rec["seconds"]}s)', flush=True)
        return str(w), rec

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = dict(pool.map(one, writers))
    payload = {'config': {'assignment': a['id'], 'draft': draft, 'writers': writers, 'chunks': chunks or [], 'model': model_label,
                          'metadata': bool(metadata), 'metadataPath': metadata_path, 'metadataEntries': len(metadata or []), 'both': both,
                          'date': datetime.now().isoformat(timespec='minutes')},
               'results': results}
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path.write_text(json.dumps(payload, indent=1))
    errors = [w for w, r in results.items() for k in ('basic', 'aligned') if k in r and 'error' in r[k]]
    if errors:
        print(f'{len(errors)} grader errors; rerun the same command to retry only those.')
    return payload


# ------------------------------------------------------------------ metrics

def qwk(a, b, lo, hi):
    """Quadratic weighted kappa for integer-valued lists on [lo, hi]. Half-points are rounded away from the mean."""
    cats = list(range(lo, hi + 1))
    idx = {c: i for i, c in enumerate(cats)}
    n = len(cats)
    O = [[0] * n for _ in range(n)]
    for x, y in zip(a, b):
        O[idx[int(round(x))]][idx[int(round(y))]] += 1
    tot = len(a)
    ra = [sum(r) for r in O]
    cb = [sum(O[i][j] for i in range(n)) for j in range(n)]
    num = den = 0.0
    for i in range(n):
        for j in range(n):
            w = (i - j) ** 2 / (n - 1) ** 2
            num += w * O[i][j]
            den += w * ra[i] * cb[j] / tot
    return 1 - num / den if den else float('nan')


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = st.mean(ra), st.mean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return num / den if den else float('nan')


def pair_metrics(ai, hum, lo, hi):
    return {'qwk': qwk(ai, hum, lo, hi), 'mae': st.mean(abs(x - y) for x, y in zip(ai, hum)),
            'signed': st.mean(x - y for x, y in zip(ai, hum)), 'exact': st.mean(1.0 if x == y else 0.0 for x, y in zip(ai, hum)),
            'within1': st.mean(1.0 if abs(x - y) <= 1 else 0.0 for x, y in zip(ai, hum))}


def compute_metrics(payload, grader, boot=1000, seed=0, rubric=None):
    rubric = rubric or assignment(payload.get('config', {}).get('assignment'))['rubric']
    rows = [(w, r) for w, r in payload['results'].items() if grader in r and 'error' not in r[grader]]
    if not rows:
        return None
    score = lambda r, cid: next(i['score'] for i in r[grader]['items'] if i['id'] == cid)
    out = {'grader': grader, 'n': len(rows), 'criteria': {}, 'total': {}, 'maxTotal': sum(r['max'] for r in rubric)}
    for crit in rubric:
        cid, lo, hi = crit['id'], crit.get('min', 0), crit['max']
        ai = [score(r, cid) for _, r in rows]
        c = [r['human']['c'][cid] for _, r in rows]
        m = [r['human']['m'][cid] for _, r in rows]
        mean = [r['human']['mean'][cid] for _, r in rows]
        out['criteria'][cid] = {
            'vsC': pair_metrics(ai, c, lo, hi), 'vsM': pair_metrics(ai, m, lo, hi),
            'vsMean': {'mae': st.mean(abs(x - y) for x, y in zip(ai, mean)), 'signed': st.mean(x - y for x, y in zip(ai, mean)),
                       'off1': st.mean(1.0 if abs(x - y) >= 1 else 0.0 for x, y in zip(ai, mean))},
            'humanHuman': pair_metrics(c, m, lo, hi),
            'aiMean': st.mean(ai), 'humanMean': st.mean(mean),
        }
    lo_t, hi_t = sum(r.get('min', 0) for r in rubric), sum(r['max'] for r in rubric)
    ai_t = [r[grader]['total'] for _, r in rows]
    c_t = [r['human']['totals']['c'] for _, r in rows]
    m_t = [r['human']['totals']['m'] for _, r in rows]
    mean_t = [r['human']['totals']['mean'] for _, r in rows]
    vs_c = dict(pair_metrics(ai_t, c_t, lo_t, hi_t), spearman=spearman(ai_t, c_t))
    vs_m = dict(pair_metrics(ai_t, m_t, lo_t, hi_t), spearman=spearman(ai_t, m_t))
    out['total'] = {
        'vsC': vs_c, 'vsM': vs_m,
        # Fair comparison: the AI against each rater individually, averaged, which is what the rater-vs-rater numbers
        # measure. Scoring against the raters' mean flatters the AI because averaging cancels part of each rater's noise.
        'vsEach': {k: (vs_c[k] + vs_m[k]) / 2 for k in ('mae', 'signed', 'qwk', 'spearman', 'exact', 'within1')},
        'vsMean': {'mae': st.mean(abs(x - y) for x, y in zip(ai_t, mean_t)), 'signed': st.mean(x - y for x, y in zip(ai_t, mean_t)),
                   'spearman': spearman(ai_t, mean_t), 'qwk': qwk(ai_t, mean_t, lo_t, hi_t)},
        'humanHuman': dict(pair_metrics(c_t, m_t, lo_t, hi_t), spearman=spearman(c_t, m_t)),
        'aiMean': st.mean(ai_t), 'humanMean': st.mean(mean_t),
    }
    for cid, c in out['criteria'].items():
        c['vsEach'] = {k: (c['vsC'][k] + c['vsM'][k]) / 2 for k in ('mae', 'signed', 'qwk', 'exact', 'within1')}
    # bootstrap over writers for total-level QWK and MAE vs mean
    rng = random.Random(seed)
    n = len(rows)
    bq, bm, bs, eq, em, es = [], [], [], [], [], []
    for _ in range(boot):
        idx = [rng.randrange(n) for _ in range(n)]
        sa, sm = [ai_t[i] for i in idx], [mean_t[i] for i in idx]
        sc, smm = [c_t[i] for i in idx], [m_t[i] for i in idx]
        bq.append(qwk(sa, sm, lo_t, hi_t)); bm.append(st.mean(abs(x - y) for x, y in zip(sa, sm))); bs.append(spearman(sa, sm))
        eq.append((qwk(sa, sc, lo_t, hi_t) + qwk(sa, smm, lo_t, hi_t)) / 2)
        em.append((st.mean(abs(x - y) for x, y in zip(sa, sc)) + st.mean(abs(x - y) for x, y in zip(sa, smm))) / 2)
        es.append((spearman(sa, sc) + spearman(sa, smm)) / 2)
    def ci(xs):
        xs = sorted(x for x in xs if not math.isnan(x))
        if len(xs) < 20:
            return [float('nan'), float('nan')]
        return [xs[int(0.025 * len(xs))], xs[max(0, int(0.975 * len(xs)) - 1)]]
    out['total']['bootstrap95'] = {'qwkVsMean': ci(bq), 'maeVsMean': ci(bm), 'spearmanVsMean': ci(bs),
                                   'qwkVsEach': ci(eq), 'maeVsEach': ci(em), 'spearmanVsEach': ci(es), 'resamples': boot}
    return out


def print_metrics(mx):
    f = lambda x: f'{x:6.2f}' if isinstance(x, (int, float)) and not math.isnan(x) else '   nan'
    print(f"\n== {mx['grader']} grader, n={mx['n']} ==")
    print(f"{'criterion':13s} {'AI':>5s} {'Hum':>5s} {'sgn':>6s} {'MAE':>6s} {'off1':>6s} | {'QWK c':>6s} {'QWK m':>6s} {'QWK hh':>6s} | {'exact c':>7s} {'exact m':>7s} {'exact hh':>8s}")
    for cid, c in mx['criteria'].items():
        print(f"{cid:13s} {c['aiMean']:5.2f} {c['humanMean']:5.2f} {c['vsMean']['signed']:+6.2f} {c['vsMean']['mae']:6.2f} {c['vsMean']['off1']:6.0%} | {f(c['vsC']['qwk'])} {f(c['vsM']['qwk'])} {f(c['humanHuman']['qwk'])} | {c['vsC']['exact']:7.0%} {c['vsM']['exact']:7.0%} {c['humanHuman']['exact']:8.0%}")
    t = mx['total']
    e, b = t['vsEach'], t['bootstrap95']
    print(f"\ntotal /{mx.get('maxTotal', '?')}: AI mean {t['aiMean']:.1f}, human mean {t['humanMean']:.1f}, signed {e['signed']:+.2f}")
    print(f"  FAIR (vs each rater, averaged): MAE {e['mae']:.2f} ({b['maeVsEach'][0]:.2f} to {b['maeVsEach'][1]:.2f}); QWK {e['qwk']:.2f} ({b['qwkVsEach'][0]:.2f} to {b['qwkVsEach'][1]:.2f}); Spearman {e['spearman']:.2f} ({b['spearmanVsEach'][0]:.2f} to {b['spearmanVsEach'][1]:.2f})")
    print(f"  rater vs rater:                 MAE {t['humanHuman']['mae']:.2f}; QWK {t['humanHuman']['qwk']:.2f}; Spearman {t['humanHuman']['spearman']:.2f}")
    print(f"  vs C: MAE {t['vsC']['mae']:.2f} QWK {t['vsC']['qwk']:.2f} | vs M: MAE {t['vsM']['mae']:.2f} QWK {t['vsM']['qwk']:.2f} | vs mean (flattering): MAE {t['vsMean']['mae']:.2f} QWK {t['vsMean']['qwk']:.2f} Spearman {t['vsMean']['spearman']:.2f}")


def disagreements(payload, grader, top):
    """Rank criteria by how much the AI-human gap exceeds the human-human gap, and show the worst essays per criterion."""
    mx = compute_metrics(payload, grader, boot=0)
    rows = [(w, r) for w, r in payload['results'].items() if grader in r and 'error' not in r[grader]]
    ranked = sorted(mx['criteria'].items(), key=lambda kv: kv[1]['vsMean']['mae'] - kv[1]['humanHuman']['mae'], reverse=True)
    print(f"\n== disagreements, {grader} grader (AI MAE vs mean minus human-human MAE; positive means the AI is worse than a second human) ==")
    for cid, c in ranked:
        print(f"{cid:13s} excess {c['vsMean']['mae'] - c['humanHuman']['mae']:+.2f}  signed {c['vsMean']['signed']:+.2f}  AI {c['aiMean']:.2f} vs human {c['humanMean']:.2f}")
    for cid, c in ranked[:top]:
        print(f"\n-- {cid}: worst essays --")
        items = []
        for w, r in rows:
            it = next(i for i in r[grader]['items'] if i['id'] == cid)
            gap = it['score'] - r['human']['mean'][cid]
            items.append((abs(gap), gap, w, it['score'], r['human']['c'][cid], r['human']['m'][cid], it['explanation']))
        for _, gap, w, s, hc, hm, expl in sorted(items, reverse=True)[:3]:
            print(f"  writer {w}: AI {s}, human {hc}/{hm} ({gap:+.1f}). {expl[:220]}")


def pooled(run_dirs, boot=1000, seed=0, level='total'):
    """Metrics pooling several runs. level='total': totals per submission (e.g. three drafts of the same writers; the bootstrap
    resamples writers, carrying all of a writer's essays together). level='item': every rubric item score as one observation on
    its own scale (for short answers across homeworks), bootstrap by submission."""
    by_writer, scales = {}, set()
    for d in run_dirs:
        payload = json.loads((Path(d) / 'results.json').read_text())
        rub = assignment(payload.get('config', {}).get('assignment'))['rubric']
        scales.add((sum(r.get('min', 0) for r in rub), sum(r['max'] for r in rub)) if level == 'total' else (min(r.get('min', 0) for r in rub), max(r['max'] for r in rub)))
        for w, r in payload['results'].items():
            by_writer.setdefault(w, []).append(r)  # same writer across runs (drafts) stays one cluster
    assert len(scales) == 1, f'runs use different scales: {scales}'
    lo_t, hi_t = scales.pop()
    writers_ = sorted(by_writer)
    rng = random.Random(seed)
    summary = {'n': None, 'writers': len(writers_), 'runs': [str(d) for d in run_dirs]}
    for grader in ('basic', 'aligned'):
        def stats(ws):
            ai, hum, c, m = [], [], [], []
            for w in ws:
                for r in by_writer[w]:
                    if grader not in r or 'error' in r[grader]:
                        continue
                    if level == 'total':
                        ai.append(r[grader]['total']); hum.append(r['human']['totals']['mean']); c.append(r['human']['totals']['c']); m.append(r['human']['totals']['m'])
                    else:
                        for it in r[grader]['items']:
                            ai.append(it['score']); hum.append(r['human']['mean'][it['id']]); c.append(r['human']['c'][it['id']]); m.append(r['human']['m'][it['id']])
            pair = lambda a, b: (st.mean(abs(x - y) for x, y in zip(a, b)), qwk(a, b, lo_t, hi_t), spearman(a, b))
            mc, qc, sc = pair(ai, c); mm, qm, sm = pair(ai, m); mh, qh, sh = pair(ai, hum)
            return {'n': len(ai), 'signed': st.mean(x - y for x, y in zip(ai, hum)),
                    'mae': (mc + mm) / 2, 'qwk': (qc + qm) / 2, 'spearman': (sc + sm) / 2,            # fair: vs each rater, averaged
                    'mae_mean': mh, 'qwk_mean': qh, 'spearman_mean': sh,                                # vs the raters' mean (flattering)
                    'mae_c': mc, 'qwk_c': qc, 'mae_m': mm, 'qwk_m': qm,
                    'hh_mae': st.mean(abs(x - y) for x, y in zip(c, m)), 'hh_qwk': qwk(c, m, lo_t, hi_t), 'hh_spearman': spearman(c, m)}
        point = stats(writers_)
        if not point['n']:
            continue
        samples = [stats([writers_[rng.randrange(len(writers_))] for _ in writers_]) for _ in range(boot)]
        def ci(key):
            xs = sorted(s[key] for s in samples if not math.isnan(s[key]))
            return (xs[int(0.025 * len(xs))], xs[max(0, int(0.975 * len(xs)) - 1)]) if len(xs) >= 20 else (float('nan'),) * 2
        summary['n'] = point['n']
        summary[grader] = {k: point[k] for k in ('signed', 'mae', 'qwk', 'spearman')}
        summary[grader]['ci95'] = {k: list(ci(k)) for k in ('signed', 'mae', 'qwk', 'spearman', 'mae_mean', 'qwk_mean', 'spearman_mean')}
        summary[grader].update({k: point[k] for k in ('mae_mean', 'qwk_mean', 'spearman_mean', 'mae_c', 'qwk_c', 'mae_m', 'qwk_m')})
        summary['humanHuman'] = {'mae': point['hh_mae'], 'qwk': point['hh_qwk'], 'spearman': point['hh_spearman']}
        print(f"\n== pooled {grader} grader over {len(run_dirs)} runs, {point['n']} {'submissions' if level == 'total' else 'item scores'} from {len(writers_)} submissions/writers (bootstrap by submission) ==")
        for key, label in (('signed', 'signed error'), ('mae', 'MAE vs each rater'), ('qwk', 'QWK vs each rater'), ('spearman', 'Spearman vs each'), ('mae_mean', 'MAE vs mean'), ('qwk_mean', 'QWK vs mean'), ('spearman_mean', 'Spearman vs mean')):
            lo, hi = ci(key)
            print(f"  {label:18s} {point[key]:+.2f} (95% CI {lo:+.2f} to {hi:+.2f})" if key == 'signed' else f"  {label:18s} {point[key]:.2f} (95% CI {lo:.2f} to {hi:.2f})")
        print(f"  vs C: MAE {point['mae_c']:.2f} QWK {point['qwk_c']:.2f} | vs M: MAE {point['mae_m']:.2f} QWK {point['qwk_m']:.2f}")
        print(f"  rater vs rater     MAE {point['hh_mae']:.2f}, QWK {point['hh_qwk']:.2f}, Spearman {point['hh_spearman']:.2f}")
    return summary


# ------------------------------------------------------------------ cli

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    g = sub.add_parser('grade')
    g.add_argument('--name', required=True)
    g.add_argument('--assignment', default=ASSIGNMENT_ID, help='assignment id from course.json (default essay-1)')
    g.add_argument('--chunk', type=int, help='training chunk 1-3')
    g.add_argument('--test', action='store_true', help='held-out test writers (only with frozen metadata)')
    g.add_argument('--writers', type=int, nargs='*', help='explicit writer ids')
    g.add_argument('--draft', type=int, default=1)
    g.add_argument('--metadata', help='metadata json; enables the aligned grader')
    g.add_argument('--both', action='store_true', help='run rubric-only and aligned')
    g.add_argument('--workers', type=int, default=4)
    g.add_argument('--limit', type=int, help='grade only the first N writers (smoke test)')
    m = sub.add_parser('metrics'); m.add_argument('run'); m.add_argument('--grader', default=None)
    pl = sub.add_parser('pooled', help='metrics over several runs, bootstrap by submission'); pl.add_argument('runs', nargs='+'); pl.add_argument('--level', choices=['total', 'item'], default='total')
    d = sub.add_parser('disagreements'); d.add_argument('run'); d.add_argument('--grader', default=None); d.add_argument('--top', type=int, default=4)
    a = ap.parse_args(argv)

    if a.cmd == 'grade':
        import app
        if not app.has_credentials():
            import providers; sys.exit(providers.missing_credentials_message() + ' Set it in backend/.env.')
        asg = assignment(a.assignment)
        split = datasets.split(asg)
        if a.writers:
            writers = [str(w) for w in a.writers]
        elif a.test:
            writers = split['test']
        elif a.chunk:
            writers = split['train']['chunks'][a.chunk - 1]
        else:
            sys.exit('give --chunk, --test, or --writers')
        if a.limit:
            writers = writers[:a.limit]
        metadata = load_metadata(a.metadata, asg) if a.metadata else None
        out_dir = RUNS / a.name
        print(f'grading {len(writers)} submissions of {asg["id"]}, draft {a.draft}, model {app.MODEL}, metadata entries {len(metadata or [])}, output {out_dir}')
        chunks = ['test'] if a.test else ([a.chunk] if a.chunk else [])
        payload = grade_writers(writers, a.draft, metadata, a.both, a.workers, out_dir, app.MODEL, chunks, a.metadata, asg)
        for grader in ('basic', 'aligned'):
            mx = compute_metrics(payload, grader)
            if mx:
                print_metrics(mx)
                (out_dir / f'metrics-{grader}.json').write_text(json.dumps(mx, indent=1))
    elif a.cmd == 'pooled':
        pooled(a.runs, level=a.level)
    else:
        payload = json.loads((Path(a.run) / 'results.json').read_text())
        graders = [a.grader] if a.grader else [g for g in ('basic', 'aligned') if any(g in r for r in payload['results'].values())]
        for grader in graders:
            if a.cmd == 'metrics':
                mx = compute_metrics(payload, grader)
                print_metrics(mx)
                (Path(a.run) / f'metrics-{grader}.json').write_text(json.dumps(mx, indent=1))
            else:
                disagreements(payload, grader, a.top)


if __name__ == '__main__':
    main()
