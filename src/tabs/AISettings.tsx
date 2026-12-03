import React, { useState } from 'react';
import { Assignment, api } from '../api';
import { useAsync, useDemo } from '../ui';

export default function AISettings({ a, reload }: { a: Assignment; reload?: () => void }) {
  const { data } = useAsync(() => api.course(), []);
  const [resetDone, setResetDone] = useState(false);
  const { replay, setReplay } = useDemo();
  const [useMetadata, setUseMetadata] = useState(true);
  const [runBaseline, setRunBaseline] = useState(true);
  return (
    <>
      <h1>AI grading settings</h1>
      <div className="form">
        <label>
          Model
          <input value={data?.model ?? ''} readOnly />
          <span className="small">Set with MODEL_PROVIDER and ANTHROPIC_MODEL or FIREWORKS_MODEL in backend/.env. Restart the backend to change it.</span>
        </label>
        <label>
          Effort
          <input value="medium" readOnly />
          <span className="small">Per-role effort; structured JSON output on both providers.</span>
        </label>
        <label className="check">
          <input type="checkbox" checked={useMetadata} onChange={e => setUseMetadata(e.target.checked)} /> Grade with calibration metadata when present
          {!a.hasMetadata && <span className="small"> (none saved yet)</span>}
        </label>
        <label className="check">
          <input type="checkbox" checked={runBaseline} onChange={e => setRunBaseline(e.target.checked)} /> Also run the rubric-only grader for comparison
        </label>
        <label className="check">
          <input type="checkbox" checked={replay} onChange={e => setReplay(e.target.checked)} /> Demo switch: replay pre-run results for roster-wide operations
        </label>
        <p className="small">
          Credentials: {data ? (data.credentials ? 'API key found, live grading available.' : 'No API key. Only replay paths work.') : '…'}
        </p>
        <p className="small">The two grader toggles are placeholders until the backend exposes a settings endpoint; the server always runs both graders.</p>
        <div>
          <button className="primary narrow" onClick={async () => { await api.reset(a.id); setResetDone(true); reload?.(); }}>Reset demo state for this assignment</button>
          <p className="small">Clears the saved calibration metadata and AI results for this assignment only, so it starts over as "Not started". {resetDone && 'Cleared.'}</p>
        </div>
      </div>
    </>
  );
}
