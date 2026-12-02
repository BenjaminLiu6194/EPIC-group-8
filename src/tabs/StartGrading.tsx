import React, { useEffect, useRef, useState } from 'react';
import { Assignment, Comparison, Row, api, isError } from '../api';
import { href } from '../router';
import { ErrorBox, Loading, maxTotal, useAsync, useDemo } from '../ui';

const FAKE_SECONDS = 10;

export default function StartGrading({ a, aid, reload }: { a: Assignment; aid: string; reload: () => void }) {
  const { replay } = useDemo();
  const { data: rows, error, loading, reload: reloadRows } = useAsync(() => api.submissions(aid), [aid]);
  const [phase, setPhase] = useState<'idle' | 'running' | 'done'>('idle');
  const [revealed, setRevealed] = useState<Set<string>>(new Set());
  const [remaining, setRemaining] = useState(FAKE_SECONDS);
  const [elapsed, setElapsed] = useState(0);
  const [runError, setRunError] = useState('');
  const [results, setResults] = useState<Record<string, Comparison> | null>(null);
  const timers = useRef<number[]>([]);
  useEffect(() => () => timers.current.forEach(clearInterval), []);

  async function start() {
    if (!rows) return;
    setPhase('running'); setRunError(''); setRevealed(new Set()); setResults(null); setElapsed(0); setRemaining(FAKE_SECONDS);
    const started = Date.now();
    const tick = window.setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 500);
    timers.current.push(tick);
    try {
      const r = await api.gradeAll(aid, replay);
      if (replay) {
        // The call returns at once; stretch the reveal over a fake ETA so the run reads as work.
        const step = (FAKE_SECONDS * 1000) / Math.max(rows.length, 1);
        rows.forEach((row, i) => timers.current.push(window.setTimeout(() => setRevealed(s => new Set(s).add(row.id)), step * (i + 1))));
        const countdown = window.setInterval(() => setRemaining(x => Math.max(0, x - 1)), 1000);
        timers.current.push(countdown);
        timers.current.push(window.setTimeout(() => { clearInterval(countdown); clearInterval(tick); setResults(r.results); setPhase('done'); reload(); reloadRows(); }, FAKE_SECONDS * 1000 + 200));
      } else {
        clearInterval(tick);
        setRevealed(new Set(Object.keys(r.results)));
        setResults(r.results); setPhase('done'); reload(); reloadRows();
      }
    } catch (e) {
      clearInterval(tick);
      setRunError(e instanceof Error ? e.message : 'Request failed');
      setPhase('idle');
    }
  }

  const graded = rows ? rows.filter(r => r.ai).length : 0;
  return (
    <>
      <h1>Start AI grading</h1>
      <p className="small">
        Grades every submission in the catalog with the aligned grader{a.hasMetadata ? ' using the saved calibration metadata' : ' (no metadata saved yet, so it falls back to rubric only)'}, and the rubric-only grader alongside for comparison.
        {replay ? ' Demo switch is on: results replay from the pre-run file behind a short ETA.' : ' Demo switch is off: this calls the model for every student.'}
      </p>
      <ErrorBox msg={error} />
      <ErrorBox msg={runError} />
      {loading && <Loading />}
      {rows && (
        <>
          <div className="runbar">
            <button className="primary narrow" disabled={phase === 'running'} onClick={start}>
              {phase === 'running' ? 'Grading…' : graded ? 'Regrade all' : 'Start AI grading'}
            </button>
            <span className="small">{rows.length} submissions · {graded} already graded</span>
            {graded > 0 && phase !== 'running' && (
              <button className="link" onClick={async () => { await api.reset(aid); reload(); reloadRows(); setPhase('idle'); setResults(null); }}>Reset demo state</button>
            )}
          </div>
          {phase === 'running' && (
            <div className="progress">
              <div className="bar"><div style={{ width: `${(100 * revealed.size) / rows.length}%` }} /></div>
              <p className="small">
                {replay ? `About ${remaining}s remaining` : `Running live for ${rows.length} submissions, ${elapsed}s elapsed. Expect a minute or two.`} · {revealed.size}/{rows.length} graded
              </p>
            </div>
          )}
          <ul className="rosterlist">
            {rows.map(r => {
              const done = phase === 'running' ? revealed.has(r.id) : !!r.ai;
              const res = results?.[r.id];
              const total = res && !isError(res.aligned) ? res.aligned?.total : r.ai?.aligned?.total;
              return (
                <li key={r.id} className={done ? 'done' : ''}>
                  <a href={href('assignments', aid, 'grade', r.id)}>{r.name}</a>
                  <span>{done ? (total !== undefined ? `${total} / ${maxTotal(a.rubric || [])}` : 'graded') : phase === 'running' ? 'queued' : 'not graded'}</span>
                </li>
              );
            })}
          </ul>
          {phase === 'done' && results && <Summary rows={rows} results={results} max={maxTotal(a.rubric || [])} />}
        </>
      )}
    </>
  );
}

function Summary({ rows, results, max }: { rows: Row[]; results: Record<string, Comparison>; max: number }) {
  const pairs = rows.map(r => ({ r, res: results[r.id] })).filter(p => p.res);
  const num = (xs: number[]) => (xs.length ? xs.reduce((s, x) => s + x, 0) / xs.length : NaN);
  const al = pairs.map(p => (!isError(p.res.aligned) && p.res.aligned ? p.res.aligned.total : NaN)).filter(x => !isNaN(x));
  const withHuman = pairs.filter(p => p.r.human);
  const mae = (key: 'basic' | 'aligned') => num(withHuman.map(p => { const s = p.res[key]; return s && !isError(s) ? Math.abs(s.total - p.r.human!.mean) : NaN; }).filter(x => !isNaN(x)));
  const flagged = withHuman.filter(p => { const s = p.res.aligned; return s && !isError(s) && Math.abs(s.total - p.r.human!.mean) >= max / 10; }).length;
  return (
    <div className="summary">
      <div><b>{pairs.length}</b><span>graded</span></div>
      <div><b>{al.length ? num(al).toFixed(1) : '–'}</b><span>mean aligned AI total / {max}</span></div>
      {withHuman.length > 0 && (
        <>
          <div><b>{num(withHuman.map(p => p.r.human!.mean)).toFixed(1)}</b><span>mean human total / {max}</span></div>
          <div><b>{mae('aligned').toFixed(2)}</b><span>mean abs. error, aligned</span></div>
          <div><b>{mae('basic').toFixed(2)}</b><span>mean abs. error, rubric only</span></div>
          <div><b>{flagged}</b><span>flagged for review (off by {max / 10}+ points)</span></div>
        </>
      )}
    </div>
  );
}
