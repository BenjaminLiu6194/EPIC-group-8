// Shared hooks and small components.
import React, { createContext, useContext, useEffect, useState } from 'react';
import { GraderSlot, HumanScores, Note, RubricItem, isError } from './api';

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, set] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    set(s => ({ ...s, loading: true, error: undefined }));
    fn()
      .then(d => live && set({ data: d, loading: false }))
      .catch(e => live && set({ loading: false, error: e instanceof Error ? e.message : 'Request failed' }));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { ...state, reload: () => setTick(t => t + 1) };
}

export const ErrorBox = ({ msg }: { msg?: string }) => (msg ? <p role="alert" className="error">{msg}</p> : null);
export const Loading = ({ text = 'Loading…' }: { text?: string }) => <p className="small">{text}</p>;
export const Chip = ({ kind = '', children }: { kind?: string; children: React.ReactNode }) => <span className={`chip ${kind}`}>{children}</span>;

// Demo switch: on = roster-wide operations replay pre-run files. Per-student paths are always live.
export const DemoContext = createContext<{ replay: boolean; setReplay: (v: boolean) => void }>({ replay: true, setReplay: () => {} });
export const useDemo = () => useContext(DemoContext);

export function DemoSwitch() {
  const { replay, setReplay } = useDemo();
  return (
    <label className="demoswitch" title="Calibrate and Start AI grading replay pre-run files when on. Compare graders and Regrade live always call the model.">
      <span className="tag">demo</span>
      <input type="checkbox" checked={replay} onChange={e => setReplay(e.target.checked)} />
      <span>Use pre-run results</span>
    </label>
  );
}

export const maxTotal = (rubric: RubricItem[]) => rubric.reduce((s, r) => s + r.max, 0);

export const FeedbackBox = ({ text, label = 'Feedback to student' }: { text: string; label?: string }) => (
  <div className="feedbackbox">
    <span className="eyebrow">{label.toUpperCase()}</span>
    <p>{text}</p>
  </div>
);

export function GraderCard({ title, subtitle, result, rubric, aligned, notes, busy }: {
  title: string; subtitle: string; result: GraderSlot; rubric: RubricItem[]; aligned?: boolean; notes?: Note[]; busy?: boolean;
}) {
  return (
    <article className={aligned ? 'aligned' : ''}>
      <p className="eyebrow">{aligned ? 'COURSE-ALIGNED' : 'BASELINE'}</p>
      <h2>{title}</h2>
      <p className="small">{subtitle}</p>
      {isError(result) ? (
        <p className="error">{result.error}</p>
      ) : result ? (
        <>
          <div className="score">
            {result.total}
            <span> / {maxTotal(rubric)}</span>
          </div>
          {rubric.map(r => {
            const item = result.items.find(x => x.id === r.id);
            return (
              <div className="item" key={r.id}>
                <b>
                  {r.label} · {item?.score ?? '–'}/{r.max}
                </b>
                <p>{item?.explanation}</p>
                {result.feedbackItems?.[r.id] && <FeedbackBox text={result.feedbackItems[r.id]} />}
              </div>
            );
          })}
          {result.studentFeedback ? <FeedbackBox text={result.studentFeedback} label="Overall feedback to student" /> : <p>{result.feedback}</p>}
          {result.feedbackError && <p className="small">{result.feedbackError}</p>}
          {aligned && (
            <details open>
              <summary>How past grading informed this result</summary>
              {(notes || []).filter(m => result.usedMetadata.includes(m.id)).map(m => (
                <div key={m.id}>
                  <p>{m.note}</p>
                  {m.evidence && <p className="small">{m.evidence}</p>}
                </div>
              ))}
              {result.usedMetadata.filter(id => !(notes || []).some(n => n.id === id)).map(id => (
                <p key={id} className="small">Applied {id}</p>
              ))}
              {!result.usedMetadata.length && <p>No additional convention applied.</p>}
            </details>
          )}
        </>
      ) : (
        <div className="empty">
          <span>—</span>
          <p>{busy ? 'Reading the response…' : 'Your comparison will appear here.'}</p>
        </div>
      )}
    </article>
  );
}

export function HumanCard({ human, rubric }: { human: HumanScores; rubric: RubricItem[] }) {
  return (
    <article className="human">
      <p className="eyebrow">HUMAN RATERS</p>
      <h2>Course staff</h2>
      <p className="small">Two trained raters, shown as the mean. Hover a row for both values.</p>
      <div className="score">
        {human.totals.mean}
        <span> / {maxTotal(rubric)}</span>
      </div>
      {rubric.map(r => (
        <div className="item" key={r.id} title={`Rater C ${human.c[r.id]} · Rater M ${human.m[r.id]}`}>
          <b>
            {r.label} · {human.mean[r.id]}/{r.max}
          </b>
          <p className="small">
            C {human.c[r.id]} · M {human.m[r.id]}
          </p>
        </div>
      ))}
    </article>
  );
}
