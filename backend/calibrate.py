"""Generate grading metadata from a graded run: the alignment pipeline.

    python backend/calibrate.py generate --run data/runs/baseline-chunk1 --out backend/metadata/essay-1.json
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
    'quote it exactly, at most 500 characters, from an essay whose two raters agreed on the score.')

NOTE_SCHEMA = {
    'type': 'object',
    'properties': {
        'note': {'type': 'string', 'description': 'The convention note, 2 to 5 sentences, starting with the criterion name and a colon.'},
        'evidence': {'type': 'string', 'description': 'One sentence with counts from the data showing the pattern.'},
        'anchors': {'type': 'array', 'description': 'At most two.', 'items': {
            'type': 'object',
            'properties': {
                'writer': {'type': 'integer'},
                'level': {'type': 'integer'},
                'quote': {'type': 'string'},
                'comment': {'type': 'string', 'description': 'Why this passage earns that level in this course.'}},
            'required': ['writer', 'level', 'quote', 'comment'], 'additionalProperties': False}}},
    'required': ['note', 'evidence', 'anchors'], 'additionalProperties': False}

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

def rubric():
    course = json.loads((ROOT / 'course.json').read_text())
    return next(a for a in course['assignments'] if a['id'] == 'essay-1')['rubric']


def rows_for(payload, grader):
    return [(w, r) for w, r in payload['results'].items() if grader in r and 'error' not in r[grader]]


def distribution(rows, cid):
    counts = {k: 0 for k in (1, 2, 3, 4)}
    for _, r in rows:
        counts[r['human']['c'][cid]] += 1
        counts[r['human']['m'][cid]] += 1
    return counts


def norms_note(rows, rub):
    totals = [r['human']['totals']['mean'] for _, r in rows]
    fours, twos_common, never_four = [], [], []
    for crit in rub:
        d = distribution(rows, crit['id'])
        n = sum(d.values())
        fours.append(d[4] / n)
        if d[2] == max(d.values()):
            twos_common.append(crit['label'].lower())
        if d[4] == 0:
            never_four.append(crit['label'].lower())
    note = (f'Course norms: the raters in this course scored strictly. Across {len(rows)} past essays the mean total was '
            f'{st.mean(totals):.0f} out of 40, with a range of {min(totals):g} to {max(totals):g}. A 4 was given in '
            f'{min(fours):.0%} to {max(fours):.0%} of ratings depending on the criterion'
            + (f', and never for {", ".join(never_four)}' if never_four else '') + '. '
            + (f'A 2 was the most common score on {", ".join(twos_common)}. ' if twos_common else '')
            + 'When torn between two levels, the raters chose the lower one.')
    return {'id': 'norms-1', 'criterion': None, 'round': 1, 'note': note,
            'evidence': f'Computed from the human score distribution of {len(rows)} essays.'}


def targets(payload, grader, top, min_excess):
    mx = experiment.compute_metrics(payload, grader, boot=0)
    ranked = sorted(mx['criteria'].items(), key=lambda kv: kv[1]['vsMean']['mae'] - kv[1]['humanHuman']['mae'], reverse=True)
    return [(cid, c) for cid, c in ranked if c['vsMean']['mae'] - c['humanHuman']['mae'] >= min_excess][:top], mx


def criterion_payload(payload, grader, cid, crit, stats, full_text, essay_text=argrewrite.essay_text):
    rows = rows_for(payload, grader)
    essays = []
    for w, r in rows:
        item = next(i for i in r[grader]['items'] if i['id'] == cid)
        essays.append({'writer': int(w), 'aiScore': item['score'], 'aiExplanation': item['explanation'],
                       'raterC': r['human']['c'][cid], 'raterM': r['human']['m'][cid],
                       'gap': item['score'] - r['human']['mean'][cid]})
    worst = sorted(essays, key=lambda e: abs(e['gap']), reverse=True)[:full_text]
    for e in worst:
        e['text'] = essay_text(e['writer'], payload['config']['draft'])
    return {
        'criterion': {'id': cid, 'label': crit['label'], 'levels': crit['levels']},
        'summary': {'essays': len(essays), 'aiMean': round(stats['aiMean'], 2), 'humanMean': round(stats['humanMean'], 2),
                    'meanSignedGap': round(stats['vsMean']['signed'], 2), 'aiAbsError': round(stats['vsMean']['mae'], 2),
                    'humanHumanAbsError': round(stats['humanHuman']['mae'], 2),
                    'humanScoreDistribution': distribution(rows, cid)},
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
    agreed = {int(w): r['human']['c'][cid] for w, r in rows if r['human']['c'][cid] == r['human']['m'][cid]}
    for k, a in enumerate(raw_anchors[:2]):
        reason = None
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
                  'writer': a['writer'], 'draft': draft, 'span': span, 'comment': a['comment']}
        if inline_excerpts:
            anchor['excerpt'] = essay_text(a['writer'], draft)[span[0]:span[1]]
        out.append(anchor)
    return out, dropped


# ------------------------------------------------------------------ commands

def generate(run, out, grader, top, min_excess, full_text, dry, essay_text=argrewrite.essay_text, inline_excerpts=False, log=print):
    payload = json.loads((Path(run) / 'results.json').read_text())
    rub = rubric(); by_id = {c['id']: c for c in rub}
    rows = rows_for(payload, grader)
    chosen, mx = targets(payload, grader, top, min_excess)
    log(f'{len(rows)} essays, grader {grader}. Targets (excess abs error over human-human): '
        + ', '.join(f'{cid} {c["vsMean"]["mae"] - c["humanHuman"]["mae"]:+.2f}' for cid, c in chosen))
    md = {'assignment': 'essay-1',
          'generatedFrom': {'split': 'backend/split.json', 'chunks': payload['config'].get('chunks', []), 'run': run, 'grader': grader,
                            'method': 'calibrate.py generate', 'model': payload['config']['model'], 'date': datetime.now().isoformat(timespec='minutes'),
                            'targets': [cid for cid, _ in chosen]},
          'notes': [norms_note(rows, rub)], 'anchors': [], 'dropped': []}
    for cid, stats in chosen:
        body = criterion_payload(payload, grader, cid, by_id[cid], stats, full_text, essay_text)
        if dry:
            log(f'  [dry] {cid}: {len(json.dumps(body))} chars payload'); continue
        res = call_model(SYSTEM, body, cid)
        md['notes'].append({'id': f'{cid}-1', 'criterion': cid, 'round': 1, 'note': res['note'], 'evidence': res['evidence']})
        anchors, dropped = resolve_anchors(res['anchors'], cid, payload['config']['draft'], rows, essay_text=essay_text, inline_excerpts=inline_excerpts)
        md['anchors'] += anchors; md['dropped'] += dropped
        log(f'  {cid}: note {len(res["note"])} chars, {len(anchors)} anchors kept, {len(dropped)} dropped')
    if not dry and out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(md, indent=2, ensure_ascii=False) + '\n')
        log(f'wrote {out}: {len(md["notes"])} notes, {len(md["anchors"])} anchors')
    return md


def revise(run, metadata_path, out, top, min_excess, full_text, dry):
    payload = json.loads((Path(run) / 'results.json').read_text())
    md = json.loads(Path(metadata_path).read_text())
    rub = rubric(); by_id = {c['id']: c for c in rub}
    rows = rows_for(payload, 'aligned')
    chosen, mx = targets(payload, 'aligned', top, min_excess)
    rnd = 1 + max([n.get('round', 1) for n in md['notes']] or [0])
    print(f'{len(rows)} essays graded with the current metadata. Remaining targets: '
          + ', '.join(f'{cid} {c["vsMean"]["mae"] - c["humanHuman"]["mae"]:+.2f}' for cid, c in chosen))
    for cid, stats in chosen:
        existing = next((n for n in md['notes'] if n.get('criterion') == cid), None)
        body = criterion_payload(payload, 'aligned', cid, by_id[cid], stats, full_text)
        body['existingNote'] = existing['note'] if existing else None
        body['usedMetadataCount'] = sum(1 for _, r in rows if any(u.startswith(cid) for u in r['aligned'].get('usedMetadata', [])))
        if dry:
            print(f'  [dry] {cid}: existing note {"yes" if existing else "no"}'); continue
        res = call_model(REVISE_SYSTEM, body, cid)
        new = {'id': f'{cid}-{rnd}', 'criterion': cid, 'round': rnd, 'note': res['note'], 'evidence': res['evidence']}
        if existing:
            md.setdefault('history', []).append(existing)
            md['notes'] = [n for n in md['notes'] if n is not existing]
        md['notes'].append(new)
        anchors, dropped = resolve_anchors(res['anchors'], cid, payload['config']['draft'], rows)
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
    if a.cmd == 'generate':
        generate(a.run, a.out, a.grader, a.top, a.min_excess, a.full_text, a.dry)
    else:
        revise(a.run, a.metadata, a.out, a.top, a.min_excess, a.full_text, a.dry)


if __name__ == '__main__':
    main()
