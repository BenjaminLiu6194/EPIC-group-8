import React from 'react';
import { Assignment, api } from '../api';
import { href } from '../router';
import { useAsync } from '../ui';

export default function Reference({ a }: { a: Assignment }) {
  const rubric = a.rubric || [];
  const isQuestions = rubric.length > 0 && rubric.every(r => r.question);
  const { data: md } = useAsync(() => api.metadata(a.id), [a.id, a.hasMetadata]);
  if (isQuestions) {
    const edits = md?.referenceEdits || [];
    return (
      <>
        <h1>Reference solutions</h1>
        <p className="small">The instructor's reference answer for each question. Where calibration found that graders accepted answers the reference does not cover, the course's accepted answer is shown alongside and takes precedence for the aligned grader.</p>
        {rubric.map(r => {
          const edit = edits.find(e => e.criterion === r.id);
          return (
            <div className="block" key={r.id}>
              <h3>{r.label}. {r.question}</h3>
              <p className="eyebrow">INSTRUCTOR REFERENCE</p>
              <p>{r.reference}</p>
              {edit && (
                <>
                  <p className="eyebrow">ACCEPTED ANSWER AFTER CALIBRATION{edit.round ? ` · ROUND ${edit.round}` : ''}</p>
                  <div className="feedbackbox"><p>{edit.text}</p></div>
                </>
              )}
            </div>
          );
        })}
      </>
    );
  }
  return (
    <>
      <h1>Reference solutions</h1>
      <div className="notice">
        <p>
          <b>No reference solution.</b> This assignment is graded against the rubric and the calibration metadata.
        </p>
        <p className="small">
          Argumentative essays have no single correct answer. Past graded essays and instructor feedback are uploaded on the{' '}
          <a href={href('assignments', a.id, 'calibrate')}>Calibrate</a> tab, and the resulting notes appear under{' '}
          <a href={href('assignments', a.id, 'metadata')}>Metadata</a>.
        </p>
      </div>
    </>
  );
}
