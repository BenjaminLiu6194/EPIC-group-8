// The original comparison page, now a tab. Always live: it calls the model .
import React, { useEffect, useState } from 'react';
import { Assignment, Comparison, HumanScores, Note, RubricItem, api } from '../api';
import { ErrorBox, GraderCard, HumanCard, QuestionList, useAsync, useDemo } from '../ui';

export default function Compare({ a, sid }: { a: Assignment; sid?: string }) {
  return <EssayCompare a={a} initialSid={sid} />;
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

function EssayCompare({ a, initialSid }: { a: Assignment; initialSid?: string }) {
  const rubric = a.rubric || [];
  const { replay } = useDemo();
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
      const r = await api.compare(a.id, edited || !sid ? { response: text } : { submissionId: sid, replay });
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
      <p className="small">Both graders read the same {a.unit || 'submission'}. {a.hasMetadata ? 'The aligned grader also receives the saved calibration metadata.' : 'No calibration metadata is saved yet, so the two graders should behave alike until you calibrate.'} {replay ? 'Demo switch is on: a chosen student shows the stored pre-run results instantly; edited or pasted text is always graded live.' : 'Demo switch is off: every comparison calls the model.'}</p>
      <div className="workspace stacked">
        <section className="picker">
          <label htmlFor="student">Choose a submission</label>
          <ErrorBox msg={rowsError} />
          <select id="student" value={sid} onChange={e => setSid(e.target.value)}>
            <option value="">Paste your own text…</option>
            {rows?.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
          <QuestionList rubric={rubric} compact />
          <div className="editorhead">
            <label htmlFor="essay">Submission</label>
            {edited && sid && <button className="link" onClick={() => setText(original)}>Restore original</button>}
          </div>
          <textarea id="essay" value={text} maxLength={20000} onChange={e => { setText(e.target.value); setResult(null); }} placeholder={`Paste a ${a.unit || 'submission'}…`} />
          {edited && sid && <p className="small">Edited: human scores no longer apply and are hidden.</p>}
          <button className="primary narrow" disabled={busy || !text.trim()} onClick={run}>{busy ? 'Comparing graders…' : replay && sid && !edited ? 'Show pre-run comparison' : 'Compare graders'}</button>
        </section>
        <hr className="divider" />
        <Results result={result} rubric={rubric} notes={md?.notes || []} human={!edited && result ? human : null} busy={busy} error={error} />
      </div>
    </>
  );
}
