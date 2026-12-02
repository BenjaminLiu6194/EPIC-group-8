import React, { useState } from 'react';
import { Assignment } from '../api';
import { href } from '../router';

export default function Reference({ a }: { a: Assignment }) {
  const [selected, setSelected] = useState<Record<string, number>>({});
  if (a.kind === 'questions') {
    return (
      <>
        <h1>Reference solutions</h1>
        <p className="small">The grader receives the selected reference for each question. Each question currently has one.</p>
        {a.questions?.map(q => (
          <div className="block" key={q.id}>
            <h3>{q.title}</h3>
            <label className="radio">
              <input type="radio" name={`ref-${q.id}`} checked={(selected[q.id] ?? 0) === 0} onChange={() => setSelected({ ...selected, [q.id]: 0 })} />
              <span>{q.reference}</span>
            </label>
          </div>
        ))}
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
