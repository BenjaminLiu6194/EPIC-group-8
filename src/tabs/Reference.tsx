import React from 'react';
import { Assignment } from '../api';
import { href } from '../router';

export default function Reference({ a }: { a: Assignment }) {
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
