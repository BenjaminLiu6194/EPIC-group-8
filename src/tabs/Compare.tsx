// The original comparison page, now a tab. Always live: it calls the model (or the offline demo for the quiz's prepared example).
import React, { useEffect, useState } from 'react';
import { Assignment, Comparison, HumanScores, Note, RubricItem, api } from '../api';
import { ErrorBox, GraderCard, HumanCard, useAsync } from '../ui';

export default function Compare({ a, sid }: { a: Assignment; sid?: string }) {
  return a.kind === 'questions' ? <QuizCompare a={a} /> : <EssayCompare a={a} initialSid={sid} />;
}

function Results({ result, rubric, notes, human, busy, error }: { result: Comparison | null; rubric: RubricItem[]; notes: Note[]; human: HumanScores | null; busy: boolean; error: string }) {
  return (
    <div className="results" aria-live="polite">
      <ErrorBox msg={error} />
      {result?.mode && <p className="mode">{result.mode}</p>}
      <div className={`cards ${human ? 'three' : ''}`}>
        <GraderCard title="Rubric only" subtitle="Original rubric + reference solution" result={result?.basic} rubric={rubric} busy={busy} />
        <GraderCard title="Informed by people" subtitle="Rubric + reference + past grading notes" result={result?.aligned} rubric={rubric} aligned notes={notes} busy={busy} />
        {human && <HumanCard human={human} rubric={rubric} />}
      </div>
    </div>
  );
}

function QuizCompare({ a }: { a: Assignment }) {
  const qs = a.questions || [];
  const [id, setId] = useState(qs[0]?.id ?? '0');
  const [text, setText] = useState('');
  const [result, setResult] = useState<Comparison | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const q = qs.find(x => x.id === id);
  async function run() {
    setBusy(true); setError(''); setResult(null);
    try {
      setResult(await api.compareLegacy(id, text));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <h1>Compare graders</h1>
      <div className="workspace">
        <section>
          <label htmlFor="question">Choose a question</label>
          <select id="question" value={id} onChange={e => { setId(e.target.value); setText(''); setResult(null); setError(''); }}>
            {qs.map(x => <option key={x.id} value={x.id}>{x.title}</option>)}
          </select>
          {q && (
            <>
              <h2>{q.prompt}</h2>
              <details>
                <summary>Reference solution & rubric</summary>
                <p>{q.reference}</p>
                {q.rubric.map(r => <p key={r.id}>{r.label} <b>{r.max} pts</b></p>)}
              </details>
              <div className="editorhead">
                <label htmlFor="answer">Student response</label>
                <button className="link" disabled={busy} onClick={() => { setText(q.examples[0].response); setResult(null); }}>Load prepared example</button>
              </div>
              <textarea id="answer" value={text} maxLength={10000} onChange={e => { setText(e.target.value); setResult(null); }} placeholder="Explain your reasoning here…" />
              <button className="primary" disabled={busy || !text.trim()} onClick={run}>{busy ? 'Comparing graders…' : 'Compare graders'}</button>
              <p className="small">Synthetic teaching examples. Scores are demonstrations, not student records.</p>
            </>
          )}
        </section>
        {q && <Results result={result} rubric={q.rubric} notes={q.metadata} human={null} busy={busy} error={error} />}
      </div>
    </>
  );
}

function EssayCompare({ a, initialSid }: { a: Assignment; initialSid?: string }) {
  const rubric = a.rubric || [];
  const { data: rows, error: rowsError } = useAsync(() => api.submissions(a.id), [a.id]);
  const { data: md } = useAsync(() => api.metadata(a.id), [a.id, a.hasMetadata]);
  const [sid, setSid] = useState(initialSid || '');
  const [text, setText] = useState('');
  const [original, setOriginal] = useState('');
  const [human, setHuman] = useState<HumanScores | null>(null);
  const [result, setResult] = useState<Comparison | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!sid) return;
    setResult(null); setError('');
    api.submission(a.id, sid).then(s => { setText(s.text); setOriginal(s.text); setHuman(s.human); }).catch(e => setError(e.message));
  }, [a.id, sid]);
  const edited = text !== original;
  async function run() {
    setBusy(true); setError(''); setResult(null);
    try {
      const r = await api.compare(a.id, edited || !sid ? { response: text } : { submissionId: sid });
      setResult(r);
      if (edited) setHuman(null); else if (r.human) setHuman(r.human);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <h1>Compare graders</h1>
      <p className="small">Always live. Both graders read the same essay. {a.hasMetadata ? 'The aligned grader also receives the saved calibration metadata.' : 'No calibration metadata is saved yet, so the two graders should behave alike until you calibrate.'}</p>
      <div className="workspace">
        <section>
          <label htmlFor="student">Choose a submission</label>
          <ErrorBox msg={rowsError} />
          <select id="student" value={sid} onChange={e => setSid(e.target.value)}>
            <option value="">Paste your own text…</option>
            {rows?.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
          <div className="editorhead">
            <label htmlFor="essay">Essay</label>
            {edited && sid && <button className="link" onClick={() => setText(original)}>Restore original</button>}
          </div>
          <textarea id="essay" className="tall" value={text} maxLength={20000} onChange={e => { setText(e.target.value); setResult(null); }} placeholder="Paste an essay…" />
          {edited && sid && <p className="small">Edited: human scores no longer apply and are hidden.</p>}
          <button className="primary" disabled={busy || !text.trim()} onClick={run}>{busy ? 'Comparing graders…' : 'Compare graders'}</button>
        </section>
        <Results result={result} rubric={rubric} notes={md?.notes || []} human={!edited && result ? human : null} busy={busy} error={error} />
      </div>
    </>
  );
}
