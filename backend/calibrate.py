"""Generate grading metadata from a graded run: the alignment pipeline.

    python backend/calibrate.py generate --run data/runs/baseline-chunk1 --out backend/metadata/essay-1.json
    python backend/calibrate.py generate --assignment saq-1 --run data/runs/saq1-baseline-chunk1 --out backend/metadata/saq-1.json
    python backend/calibrate.py revise   --run data/runs/round1-chunk2 --metadata backend/metadata/essay-1.json --out backend/metadata/essay-1.json

The code does the diagnosis: it ranks criteria by how much the AI's error exceeds the human-human error, computes
the course-norms note from the score distribution, and resolves anchor quotes to character spans. The model does
the writing: one call per target criterion, given every essay's AI score, AI explanation, and both human scores,
plus the full text of the essays with the largest gaps. Output is the metadata format in TODO.md.
"""
import argparse, json, statistics as st, sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import argrewrite  # noqa: E402
import datasets  # noqa: E402
import experiment  # noqa: E402

ROOT = Path(__file__).resolve().parent

SYSTEM = (
    'You are a grading calibration analyst for a college writing course. You are shown, for one rubric criterion, how an '
    'AI grader scored past essays next to the scores two trained human raters gave, with the AI\'s own justification for '
    'each score. Your job is to write a short note that tells a future AI grader how the human raters applied this criterion, '
    'so that it scores the way they did. Describe what the raters did in concrete, checkable terms (thresholds, what counted, '
    'what did not), in the past tense, as course conventions. Do not mention the AI, the analysis, or these instructions in the '
    'note. Do not name or describe individual students. If the raters were lenient somewhere, say so; do not assume the gap '
    'is always in one direction. Where a short verbatim passage from an essay would show what a given score level looks like, '
    'quote it exactly, at most 500 characters, from an essay whose two raters agreed on the score. '
    'If the rubric item has a reference answer and the raters accepted answers the reference does not cover (or rejected '
    'answers it seems to allow), also write a revisedReference: the reference answer rewritten so that it states what the '
    'raters actually accepted, in the instructor\'s voice. Otherwise leave revisedReference empty.')

NOTE_SCHEMA = {
    'type': 'object',
    'properties': {
        'note': {'type': 'string', 'description': 'The convention note, 2 to 5 sentences, starting with the criterion name and a colon.'},
        'evidence': {'type': 'string', 'description': 'One sentence with counts from the data showing the pattern.'},
        'revisedReference': {'type': 'string', 'description': 'Rewritten reference answer, or empty string if the rubric item has no reference answer or it needs no change.'},
        'anchors': {'type': 'array', 'description': 'At most two.', 'items': {
            'type': 'object',
            'properties': {
                'writer': {'type': 'string', 'description': 'The writer id exactly as given in the data.'},
                'level': {'type': 'integer'},
                'quote': {'type': 'string'},
                'comment': {'type': 'string', 'description': 'Why this passage earns that level in this course.'}},
            'required': ['writer', 'level', 'quote', 'comment'], 'additionalProperties': False}}},
    'required': ['note', 'evidence', 'revisedReference', 'anchors'], 'additionalProperties': False}

REVISE_SYSTEM = SYSTEM + (
    ' You will also see the note that was already in use and how the grader performed with it. Revise the note so the '
    'remaining disagreements shrink: tighten thresholds, remove guidance that overshot, add what is missing. Return the full '
    'revised note, not a diff. If the existing note worked well, return it unchanged with the same anchors omitted.')


def call_model(system, payload, label):
    import anthropic, app
    result = anthropic.Anthropic(timeout=300, max_retries=2).beta.messages.create(
        model=app.MODEL, max_tokens=16000,
        betas=['server-side-fallback-2026-07-01'], fallbacks='default',
        output_config={'effort': 'high', 'format': {'type': 'json_schema', 'schema': NOTE_SCHEMA}},
        system=system,
        messages=[{'role': 'user', 'content': json.dumps(payload)}])
    if result.stop_reason != 'end_turn':
        raise RuntimeError(f'{label}: model stopped with {result.stop_reason}')
    return json.loads(next(b.text for b in result.content if b.type == 'text'))


# ------------------------------------------------------------------ diagnosis (code)

def rubric(aid='essay-1'):
    return experiment.assignment(aid)['rubric']


def rows_for(payload, grader):
    return [(w, r) for w, r in payload['results'].items() if grader in r and 'error' not in r[grader]]


def distribution(rows, cid, lo=None, hi=None):
    scores = [r['human'][g][cid] for _, r in rows for g in ('c', 'm')]
    lo = min(scores) if lo is None else lo; hi = max(scores) if hi is None else hi
    counts = {k: 0 for k in range(min(lo, min(scores)), max(hi, max(scores)) + 1)}
    for v in scores:
        counts[v] += 1
    return counts


def distribution_any(rows, cid, lo, hi):
    counts = {k: 0 for k in range(lo, hi + 1)}
    for _, r in rows:
        counts[r['human']['c'][cid]] += 1
        counts[r['human']['m'][cid]] += 1
    return counts


def norms_note(rows, rub):
    """Course-norms note computed in code from the human score distribution. Works for any integer scale."""
    totals = [r['human']['totals']['mean'] for _, r in rows]
    max_total = sum(c['max'] for c in rub)
    lo, hi = min(c.get('min', 0) for c in rub), max(c['max'] for c in rub)
    tops, modes, never_top = [], [], []
    for crit in rub:
        d = distribution_any(rows, crit['id'], lo, hi)
        n = sum(d.values())
        tops.append(d[hi] / n)
        modes.append(max(d, key=d.get))
        if d[hi] == 0:
            never_top.append(crit['label'].lower())
    mode_text = ', '.join(f'{c["label"]} {m}' for c, m in zip(rub, modes))
    mean_top = st.mean(tops)
    strictness = 'strictly' if mean_top < 0.25 else ('generously' if mean_top > 0.6 else 'in the middle of the scale')
    note = (f'Course norms: the raters in this course scored {strictness}. Across {len(rows)} past submissions the mean total was '
            f'{st.mean(totals):.0f} out of {max_total}, with a range of {min(totals):g} to {max(totals):g}. The top score of {hi} was given in '
            f'{min(tops):.0%} to {max(tops):.0%} of ratings depending on the item'
            + (f', and never for {", ".join(never_top)}' if never_top else '') + f'. Most common score per item: {mode_text}. '
            + ('When torn between two levels, the raters chose the lower one.' if mean_top < 0.4 else 'When torn between two levels, the raters chose the higher one.'))
    return {'id': 'norms-1', 'criterion': None, 'round': 1, 'note': note,
            'evidence': f'Computed from the human score distribution of {len(rows)} submissions.'}


BIAS_TRIGGER = 0.5  # a systematic signed error of at least this many points also makes a criterion a target


def priority(c):
    """How much a criterion needs a note: error beyond the human-human gap, plus any systematic bias beyond the trigger."""
    excess = c['vsMean']['mae'] - c['humanHuman']['mae']
    return excess + max(0.0, abs(c['vsMean']['signed']) - BIAS_TRIGGER)


def targets(payload, grader, top, min_excess, rub=None):
    """Criteria to write notes for: AI error exceeds the human-human error by min_excess, or the AI is biased by
    BIAS_TRIGGER or more in one direction (which the excess rule can miss when the humans disagree too)."""
    mx = experiment.compute_metrics(payload, grader, boot=0, rubric=rub)
    ranked = sorted(mx['criteria'].items(), key=lambda kv: priority(kv[1]), reverse=True)
    chosen = [(cid, c) for cid, c in ranked
              if (c['vsMean']['mae'] - c['humanHuman']['mae'] >= max(min_excess, 1e-9)) or abs(c['vsMean']['signed']) >= BIAS_TRIGGER]
    return chosen[:top], mx


def criterion_payload(payload, grader, cid, crit, stats, full_text, essay_text=argrewrite.essay_text):
    rows = rows_for(payload, grader)
    essays = []
    for w, r in rows:
        item = next(i for i in r[grader]['items'] if i['id'] == cid)
        essays.append({'writer': w, 'aiScore': item['score'], 'aiExplanation': item['explanation'],
                       'raterC': r['human']['c'][cid], 'raterM': r['human']['m'][cid],
                       'gap': item['score'] - r['human']['mean'][cid]})
    worst = sorted(essays, key=lambda e: abs(e['gap']), reverse=True)[:full_text]
    for e in worst:
        e['text'] = essay_text(e['writer'], payload['config']['draft'])
    return {
        'criterion': {'id': cid, 'label': crit['label'], 'levels': crit.get('levels'), 'question': crit.get('question'), 'referenceAnswer': crit.get('reference'),
                      'scale': f"{crit.get('min', 0)} to {crit['max']}"},
        'summary': {'essays': len(essays), 'aiMean': round(stats['aiMean'], 2), 'humanMean': round(stats['humanMean'], 2),
                    'meanSignedGap': round(stats['vsMean']['signed'], 2), 'aiAbsError': round(stats['vsMean']['mae'], 2),
                    'humanHumanAbsError': round(stats['humanHuman']['mae'], 2),
                    'humanScoreDistribution': distribution(rows, cid, crit.get('min', 0), crit['max'])},
        'essays': sorted(essays, key=lambda e: (e['raterC'] + e['raterM'], e['writer'])),
        'fullTextIncludedFor': [e['writer'] for e in worst],
    }


def locate(quote, text):
    """Character span of a verbatim quote, tolerant of whitespace differences. None if not found."""
    i = text.find(quote)
    if i >= 0:
        return [i, i + len(quote)]
    norm = ' '.join(quote.split())
    collapsed, index = [], []
    prev_space = False
    for pos, ch in enumerate(text):
        if ch.isspace():
            if prev_space:
                continue
            ch, prev_space = ' ', True
        else:
            prev_space = False
        collapsed.append(ch); index.append(pos)
    j = ''.join(collapsed).find(norm)
    if j < 0:
        return None
    return [index[j], index[j + len(norm) - 1] + 1]


def resolve_anchors(raw_anchors, cid, draft, rows, max_len=500, essay_text=argrewrite.essay_text, inline_excerpts=False):
    """Check each anchor (agreed human score, verbatim quote) and turn the quote into a span. With inline_excerpts the quote
    text is stored in the anchor too, for essays that are not in data/argrewrite/ (uploads). Never inline for committed files."""
    out, dropped = [], []
    agreed = {str(w): r['human']['c'][cid] for w, r in rows if r['human']['c'][cid] == r['human']['m'][cid]}
    for k, a in enumerate(raw_anchors[:2]):
        reason = None
        a = dict(a, writer=str(a['writer']))
        if a['writer'] not in agreed:
            reason = 'raters did not agree on this essay'
        elif agreed[a['writer']] != a['level']:
            reason = f'raters gave {agreed[a["writer"]]}, not {a["level"]}'
        elif len(a['quote']) > max_len:
            reason = 'quote too long'
        else:
            try:
                span = locate(a['quote'], essay_text(a['writer'], draft))
            except (OSError, KeyError):
                span = None
            if not span:
                reason = 'quote not found verbatim in the essay'
        if reason:
            dropped.append({'writer': a['writer'], 'reason': reason}); continue
        anchor = {'id': f'{cid}-a{a["level"]}' + ('' if k == 0 else f'-{k}'), 'criterion': cid, 'score': a['level'],
                  'writer': int(a['writer']) if a['writer'].isdigit() else a['writer'], 'draft': draft, 'span': span, 'comment': a['comment']}
        if inline_excerpts:
            anchor['excerpt'] = essay_text(a['writer'], draft)[span[0]:span[1]]
        out.append(anchor)
    return out, dropped


# ------------------------------------------------------------------ commands

def generate(run, out, grader, top, min_excess, full_text, dry, essay_text=None, inline_excerpts=False, log=print, assignment=None):
    payload = json.loads((Path(run) / 'results.json').read_text())
    aid = (assignment or {}).get('id') or payload.get('config', {}).get('assignment', 'essay-1')
    asg = assignment or experiment.assignment(aid)
    asg = datasets.with_rubric(asg)
    if essay_text is None:
        essay_text = lambda w, d=None: datasets.text(asg, str(w))
    rub = asg['rubric']; by_id = {c['id']: c for c in rub}
    rows = rows_for(payload, grader)
    chosen, mx = targets(payload, grader, top, min_excess, rub)
    log(f'{len(rows)} submissions, grader {grader}. Targets (excess abs error over human-human): '
        + ', '.join(f'{cid} {c["vsMean"]["mae"] - c["humanHuman"]["mae"]:+.2f}' for cid, c in chosen))
    md = {'assignment': aid,
          'generatedFrom': {'split': 'backend/split.json', 'chunks': payload['config'].get('chunks', []), 'run': run, 'grader': grader,
                            'method': 'calibrate.py generate', 'model': payload['config']['model'], 'date': datetime.now().isoformat(timespec='minutes'),
                            'targets': [cid for cid, _ in chosen]},
          'notes': [norms_note(rows, rub)], 'anchors': [], 'referenceEdits': [], 'dropped': []}
    for cid, stats in chosen:
        body = criterion_payload(payload, grader, cid, by_id[cid], stats, full_text, essay_text)
        if dry:
            log(f'  [dry] {cid}: {len(json.dumps(body))} chars payload'); continue
        res = call_model(SYSTEM, body, cid)
        md['notes'].append({'id': f'{cid}-1', 'criterion': cid, 'round': 1, 'note': res['note'], 'evidence': res['evidence']})
        if res.get('revisedReference', '').strip() and by_id[cid].get('reference'):
            md['referenceEdits'].append({'id': f'{cid}-ref-1', 'criterion': cid, 'round': 1, 'text': res['revisedReference'].strip(), 'original': by_id[cid]['reference']})
        anchors, dropped = resolve_anchors(res['anchors'], cid, payload['config']['draft'], rows, essay_text=essay_text, inline_excerpts=inline_excerpts)
        md['anchors'] += anchors; md['dropped'] += dropped
        log(f'  {cid}: note {len(res["note"])} chars, {len(anchors)} anchors kept, {len(dropped)} dropped' + (', reference revised' if res.get('revisedReference', '').strip() else ''))
    if not dry and out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(md, indent=2, ensure_ascii=False) + '\n')
        log(f'wrote {out}: {len(md["notes"])} notes, {len(md["anchors"])} anchors')
    return md


def revise(run, metadata_path, out, top, min_excess, full_text, dry, assignment=None):
    payload = json.loads((Path(run) / 'results.json').read_text())
    md = json.loads(Path(metadata_path).read_text())
    aid = (assignment or {}).get('id') or payload.get('config', {}).get('assignment', 'essay-1')
    asg = datasets.with_rubric(assignment or experiment.assignment(aid))
    essay_text = lambda w, d=None: datasets.text(asg, str(w))
    rub = asg['rubric']; by_id = {c['id']: c for c in rub}
    rows = rows_for(payload, 'aligned')
    chosen, mx = targets(payload, 'aligned', top, min_excess, rub)
    rnd = 1 + max([n.get('round', 1) for n in md['notes']] or [0])
    print(f'{len(rows)} essays graded with the current metadata. Remaining targets: '
          + ', '.join(f'{cid} {c["vsMean"]["mae"] - c["humanHuman"]["mae"]:+.2f}' for cid, c in chosen))
    for cid, stats in chosen:
        existing = next((n for n in md['notes'] if n.get('criterion') == cid), None)
        body = criterion_payload(payload, 'aligned', cid, by_id[cid], stats, full_text, essay_text)
        body['existingNote'] = existing['note'] if existing else None
        existing_ref = next((e for e in md.get('referenceEdits', []) if e.get('criterion') == cid), None)
        body['existingRevisedReference'] = existing_ref['text'] if existing_ref else None
        body['usedMetadataCount'] = sum(1 for _, r in rows if any(u.startswith(cid) for u in r['aligned'].get('usedMetadata', [])))
        if dry:
            print(f'  [dry] {cid}: existing note {"yes" if existing else "no"}'); continue
        res = call_model(REVISE_SYSTEM, body, cid)
        new = {'id': f'{cid}-{rnd}', 'criterion': cid, 'round': rnd, 'note': res['note'], 'evidence': res['evidence']}
        if existing:
            md.setdefault('history', []).append(existing)
            md['notes'] = [n for n in md['notes'] if n is not existing]
        md['notes'].append(new)
        if res.get('revisedReference', '').strip() and by_id[cid].get('reference'):
            md['referenceEdits'] = [e for e in md.get('referenceEdits', []) if e.get('criterion') != cid]
            md['referenceEdits'].append({'id': f'{cid}-ref-{rnd}', 'criterion': cid, 'round': rnd, 'text': res['revisedReference'].strip(), 'original': by_id[cid]['reference']})
        anchors, dropped = resolve_anchors(res['anchors'], cid, payload['config']['draft'], rows, essay_text=essay_text)
        if anchors:
            md['anchors'] = [a for a in md['anchors'] if a.get('criterion') != cid] + anchors
        md.setdefault('dropped', []).extend(dropped)
        print(f'  {cid}: round {rnd} note, {len(anchors)} anchors, {len(dropped)} dropped')
    if not dry:
        md['generatedFrom'].setdefault('revisions', []).append({'run': run, 'round': rnd, 'date': datetime.now().isoformat(timespec='minutes'), 'targets': [c for c, _ in chosen]})
        Path(out).write_text(json.dumps(md, indent=2, ensure_ascii=False) + '\n')
        print(f'wrote {out}: {len(md["notes"])} notes, {len(md["anchors"])} anchors')
    return md


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('generate', 'revise'):
        p = sub.add_parser(name)
        p.add_argument('--run', required=True, help='run folder with results.json')
        p.add_argument('--assignment', default=None, help='assignment id; defaults to the one recorded in the run')
        p.add_argument('--out', required=True)
        p.add_argument('--top', type=int, default=4, help='max criteria to write notes for')
        p.add_argument('--min-excess', type=float, default=0.0, help='only criteria whose AI error exceeds human-human error by this much')
        p.add_argument('--full-text', type=int, default=5, help='essays with the largest gaps whose full text is shown')
        p.add_argument('--dry', action='store_true', help='show targets and payload sizes without calling the model')
        if name == 'generate':
            p.add_argument('--grader', default='basic')
        else:
            p.add_argument('--metadata', required=True)
    a = ap.parse_args(argv)
    import app
    if not a.dry and not app.has_credentials():
        sys.exit('ANTHROPIC_API_KEY missing in backend/.env')
    asg = experiment.assignment(a.assignment) if a.assignment else None
    if a.cmd == 'generate':
        generate(a.run, a.out, a.grader, a.top, a.min_excess, a.full_text, a.dry, assignment=asg)
    else:
        revise(a.run, a.metadata, a.out, a.top, a.min_excess, a.full_text, a.dry, assignment=asg)


if __name__ == '__main__':
    main()
