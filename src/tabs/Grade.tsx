import React, { useState } from 'react';
import { Assignment, Comparison, RubricItem, api, fmtDate, isError } from '../api';
import { href, navigate } from '../router';
import { Chip, ErrorBox, FeedbackBox, Loading, QuestionList, useAsync } from '../ui';

export default function Grade({ a, sid, aid, reload }: { a: Assignment; sid?: string; aid: string; reload: () => void }) {
  return sid ? <StudentDetail a={a} aid={aid} sid={sid} reloadAssignment={reload} /> : <Catalog a={a} aid={aid} />;
}

function Catalog({ a, aid }: { a: Assignment; aid: string }) {
  const { data: rows, error, loading } = useAsync(() => api.submissions(aid), [aid, a.gradedCount]);
  return (
    <>
      <h1>Grade</h1>
      <p className="small">
        Student names are fictional. {a.unit === 'homework' ? 'Answers are real student work from the Mohler short-answer corpus' : 'Essays are real student writing from the ArgRewrite corpus'}; keep them inside the app.
      </p>
      <ErrorBox msg={error} />
      {loading && <Loading />}
      {rows && (
        <table className="catalog">
          <thead>
            <tr>
              <th>Student</th>
              <th>Submitted</th>
              <th className="num">Human</th>
              <th className="num">Rubric-only AI</th>
              <th className="num">Aligned AI</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.id} onClick={() => navigate('assignments', aid, 'grade', r.id)} tabIndex={0} onKeyDown={e => e.key === 'Enter' && navigate('assignments', aid, 'grade', r.id)}>
                <td>
                  <b>{r.name}</b>
                  <span className="small"> · {r.label}</span>
                </td>
                <td>{fmtDate(r.submittedAt)}</td>
                <td className="num" title={r.human ? `C ${r.human.c} · M ${r.human.m}` : ''}>{r.human ? r.human.mean : '–'}</td>
                <td className="num">{slot(r.ai?.basic)}</td>
                <td className="num">{slot(r.ai?.aligned)}</td>
                <td>{r.ai ? <Chip kind="info">{r.ai.mode === 'replay' ? 'AI graded (replay)' : 'AI graded'}</Chip> : <Chip>Submitted</Chip>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

const slot = (s: { total?: number; error?: string } | null | undefined) => (!s ? '–' : s.error ? <span className="error inline">err</span> : s.total);

function StudentDetail({ a, aid, sid, reloadAssignment }: { a: Assignment; aid: string; sid: string; reloadAssignment: () => void }) {
  const { data: sub, error, loading, reload } = useAsync(() => api.submission(aid, sid), [aid, sid]);
  const [busy, setBusy] = useState(false);
  const [gradeError, setGradeError] = useState('');
  const rubric: RubricItem[] = a.rubric || [];
  async function regrade() {
    setBusy(true);
    setGradeError('');
    try {
      await api.gradeOne(aid, sid);
      reload();
      reloadAssignment();
    } catch (e) {
      setGradeError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }
  const result: Comparison | null = sub?.result ?? null;
  const basic = result && !isError(result.basic) ? result.basic : null;
  const aligned = result && !isError(result.aligned) ? result.aligned : null;
  return (
    <>
      <nav className="crumbs">
        <a href={href('assignments', aid, 'grade')}>Grade</a> <span>/</span> <span>{sub?.name || sid}</span>
      </nav>
      <ErrorBox msg={error} />
      {loading && <Loading />}
      {sub && (
        <>
          <div className="detailhead">
            <h1>{sub.name}</h1>
            <div className="actions">
              <a className="button" href={href('assignments', aid, 'compare', sid)}>
                Open in Compare graders
              </a>
              <button className="primary narrow" disabled={busy} onClick={regrade}>
                {busy ? 'Grading live…' : 'Regrade live'}
              </button>
            </div>
          </div>
          <ErrorBox msg={gradeError} />
          {result && (
            <p className="mode">
              {result.mode === 'replay' ? 'Replayed from pre-run results' : 'Graded live'}
              {result.gradedAt ? ` · ${fmtDate(result.gradedAt)}` : ''}
              {result.metadataUsed === false ? ' · no metadata was available' : ''}
            </p>
          )}
          <div className="detail">
            <div className="essay">
              {rubric.every(r => r.question) && (
                <details open>
                  <summary>Questions</summary>
                  <QuestionList rubric={rubric} />
                </details>
              )}
              <p className="eyebrow">SUBMISSION</p>
              <pre>{sub.text}</pre>
              {sub.feedback && (
                <details>
                  <summary>Expert feedback on this draft (instructor view)</summary>
                  <p className="eyebrow">STRENGTHS</p>
                  <ul>{sub.feedback.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul>
                  <p className="eyebrow">AREAS TO IMPROVE</p>
                  <ul>{sub.feedback.improvements.map((s, i) => <li key={i}>{s}</li>)}</ul>
                </details>
              )}
            </div>
            <div className="scores">
              <table className="rubric scoring">
                <thead>
                  <tr>
                    <th>Criterion</th>
                    {sub.human && <th className="num" title="Mean of raters C and M">Human</th>}
                    <th className="num">Rubric-only</th>
                    <th className="num">Aligned</th>
                  </tr>
                </thead>
                <tbody>
                  {rubric.map(r => (
                    <tr key={r.id} title={sub.human ? `C ${sub.human.c[r.id]} · M ${sub.human.m[r.id]}` : ''}>
                      <td>{r.label}</td>
                      {sub.human && <td className="num">{sub.human.mean[r.id]}</td>}
                      <td className="num">{basic?.items.find(i => i.id === r.id)?.score ?? '–'}</td>
                      <td className="num">{aligned?.items.find(i => i.id === r.id)?.score ?? '–'}</td>
                    </tr>
                  ))}
                  <tr className="total">
                    <td>Total</td>
                    {sub.human && <td className="num">{sub.human.totals.mean}</td>}
                    <td className="num">{basic?.total ?? '–'}</td>
                    <td className="num">{aligned?.total ?? '–'}</td>
                  </tr>
                </tbody>
              </table>
              {!result && <p className="small">Not AI graded yet. Use Regrade live for this student, or Start AI grading for the whole class.</p>}
              {result && isError(result.aligned) && <ErrorBox msg={`Aligned grader: ${result.aligned.error}`} />}
              {result && isError(result.basic) && <ErrorBox msg={`Rubric-only grader: ${result.basic.error}`} />}
              {aligned && (
                <div className="block">
                  <p className="eyebrow">ALIGNED GRADER EXPLANATIONS</p>
                  {rubric.map(r => (
                    <div className="item" key={r.id}>
                      <b>{r.label}</b>
                      <p>{aligned.items.find(i => i.id === r.id)?.explanation}</p>
                      {aligned.feedbackItems?.[r.id] && <FeedbackBox text={aligned.feedbackItems[r.id]} />}
                    </div>
                  ))}
                  {aligned.studentFeedback ? <FeedbackBox text={aligned.studentFeedback} label="Overall feedback to student" /> : <p>{aligned.feedback}</p>}
                  {!aligned.feedbackItems && <p className="small">Student feedback is written on live grading only. Press Regrade live to generate it.</p>}
                  {aligned.usedMetadata.length > 0 && <p className="small">Applied metadata: {aligned.usedMetadata.join(', ')}</p>}
                </div>
              )}
              {basic && (
                <details>
                  <summary>Rubric-only grader explanations</summary>
                  {rubric.map(r => (
                    <div className="item" key={r.id}>
                      <b>{r.label}</b>
                      <p>{basic.items.find(i => i.id === r.id)?.explanation}</p>
                      {basic.feedbackItems?.[r.id] && <FeedbackBox text={basic.feedbackItems[r.id]} />}
                    </div>
                  ))}
                  {basic.studentFeedback ? <FeedbackBox text={basic.studentFeedback} label="Overall feedback to student" /> : <p>{basic.feedback}</p>}
                </details>
              )}
            </div>
          </div>
        </>
      )}
    </>
  );
}
