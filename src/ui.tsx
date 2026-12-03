// Shared hooks and small components.
import React, { createContext, useContext, useEffect, useState } from 'react';
import { CalibrationReport, GraderSlot, HumanScores, MetricBlock, Note, RubricItem, isError } from './api';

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

// The questions behind a question-style rubric, so a submission's "Q1: ..." answers can be read against them.
export function QuestionList({ rubric, compact = false }: { rubric: RubricItem[]; compact?: boolean }) {
  if (!rubric.length || !rubric.every(r => r.question)) return null;
  return (
    <ol className={`questions ${compact ? 'compact' : ''}`}>
      {rubric.map(r => (
        <li key={r.id}>
          <b>{r.label}</b> {r.question}
          {!compact && r.reference && <span className="small ref">Reference: {r.reference}</span>}
        </li>
      ))}
    </ol>
  );
}

// Calibration report: agreement with the human raters, each metric with a plain-language caption.
const metrics = (unit: string, max: number): { key: keyof MetricBlock; label: string; caption: string; fmt: (v: number) => string }[] => [
  { key: 'signed', label: 'Mean signed error', caption: `How generous the grader is. Positive means it scores above the raters, out of ${max}. Zero is ideal. Not shown for rater vs rater: the sign has no meaning between two raters.`, fmt: v => (v > 0 ? '+' : '') + v.toFixed(2) },
  { key: 'mae', label: 'Mean absolute error', caption: `Typical distance from the raters' score, out of ${max}, ignoring direction. Lower is better.`, fmt: v => v.toFixed(2) },
  { key: 'qwk', label: 'Weighted kappa', caption: 'Agreement beyond chance, from 0 (chance) to 1 (perfect). A two-point miss counts more than a one-point miss.', fmt: v => v.toFixed(2) },
  { key: 'spearman', label: 'Spearman rho', caption: `Whether the grader orders ${unit}s best to worst the way the raters do, from -1 to 1. Blind to generosity.`, fmt: v => v.toFixed(2) },
];
const fmtOrDash = (v: number | null | undefined, fmt: (v: number) => string) => (v === null || v === undefined ? '–' : fmt(v));

export function CalibrationReportView({ report, unit = 'submission', max = 40 }: { report: CalibrationReport; unit?: string; max?: number }) {
  const METRICS = metrics(unit, max);
  const cols: { title: string; block: Partial<MetricBlock> | null }[] = [
    { title: 'Rubric only', block: report.before },
    ...(report.after ? [{ title: 'Aligned', block: report.after }] : []),
    { title: 'Rater vs rater', block: { mae: report.humanHuman.mae, qwk: report.humanHuman.qwk, spearman: report.humanHuman.spearman } },
  ];
  return (
    <div className="report">
      <p className="eyebrow">CALIBRATION REPORT</p>
      <p className="small">Measured on {report.source}. Each grader is scored against each human rater separately and the two results averaged, which is the same comparison the rater-vs-rater column makes between the two humans. Scoring against the raters' average would flatter the grader, because averaging cancels part of each rater's noise.</p>
      <table className="rubric reporttable">
        <thead>
          <tr>
            <th>Metric</th>
            {cols.map(c => <th key={c.title} className="num">{c.title}</th>)}
          </tr>
        </thead>
        <tbody>
          {METRICS.map(m => (
            <tr key={m.key}>
              <td>
                <b>{m.label}</b>
                <span className="small caption">{m.caption}</span>
              </td>
              {cols.map(c => (
                <td key={c.title} className="num">
                  {c.block && m.key in c.block ? fmtOrDash(c.block[m.key] as number | null, m.fmt) : <span className="small">n/a</span>}
                  {c.block && c.block.ci95 && c.block.ci95[m.key as 'signed' | 'mae' | 'qwk' | 'spearman'] && (
                    <span className="small ci">{(c.block.ci95[m.key as 'signed' | 'mae' | 'qwk' | 'spearman'] as number[]).map(x => (m.key === 'signed' && x > 0 ? '+' : '') + x.toFixed(2)).join(' to ')}</span>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {report.criteria && (
        <>
          <p className="small">Criteria ranked by how much further the grader was from the raters than the raters were from each other. Positive values are where notes were written.</p>
          <table className="rubric reporttable">
            <thead>
              <tr><th>Criterion</th><th className="num">Grader vs raters</th><th className="num">Rater vs rater</th><th className="num">Excess</th><th className="num">Generosity</th></tr>
            </thead>
            <tbody>
              {report.criteria.map(c => (
                <tr key={c.id} className={c.excess > 0 ? 'target' : ''}>
                  <td>{c.id}</td>
                  <td className="num">{c.mae.toFixed(2)}</td>
                  <td className="num">{c.humanHumanMae.toFixed(2)}</td>
                  <td className="num">{(c.excess > 0 ? '+' : '') + c.excess.toFixed(2)}</td>
                  <td className="num">{(c.signed > 0 ? '+' : '') + c.signed.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}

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
