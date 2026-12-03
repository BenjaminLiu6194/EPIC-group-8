import React, { useEffect, useRef, useState } from 'react';
import { Assignment, Metadata, api } from '../api';
import { href } from '../router';
import { CalibrationReportView, ErrorBox, useDemo } from '../ui';

const STEPS = ['Load past submissions and scores', 'Grade with rubric only', 'Compare to human scores', 'Rank disagreements by criterion', 'Write grading notes', 'Verify on held-back chunk'];
const STEP_MS = 900;

export default function Calibrate({ a, aid, reload }: { a: Assignment; aid: string; reload: () => void }) {
  const { replay } = useDemo();
  const unit = a.unit || 'submission';
  const [files, setFiles] = useState<File[]>([]);
  const [step, setStep] = useState(-1);
  const [error, setError] = useState('');
  const [done, setDone] = useState<Metadata | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const timers = useRef<number[]>([]);
  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  function launch() {
    setError(''); setDone(null); setStep(0); setElapsed(0);
    timers.current.forEach(clearTimeout); timers.current = [];
    if (replay) {
      STEPS.forEach((_, i) => timers.current.push(window.setTimeout(() => setStep(i + 1), STEP_MS * (i + 1))));
      timers.current.push(window.setTimeout(async () => {
        try {
          const r = await api.calibrate(aid, true, files.map(f => f.name));
          setDone(r.metadata); reload();
        } catch (e) {
          setError(e instanceof Error ? e.message : 'Request failed'); setStep(-1);
        }
      }, STEP_MS * STEPS.length));
      return;
    }
    // Live: one request does everything. Grading the upload takes a couple of minutes, so show step 2 as active while waiting.
    if (!files.length) { setError('Choose the zip of past graded work first.'); setStep(-1); return; }
    const started = Date.now();
    timers.current.push(window.setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000));
    timers.current.push(window.setTimeout(() => setStep(1), STEP_MS));
    api.calibrateLive(aid, files[0])
      .then(r => { setStep(STEPS.length); setDone(r.metadata); reload(); })
      .catch(e => { setError(e instanceof Error ? e.message : 'Request failed'); setStep(-1); })
      .finally(() => { timers.current.forEach(clearInterval); });
  }
  const running = step >= 0 && !done && !error;
  return (
    <>
      <h1>Calibrate AI grading</h1>
      <p className="small">
        Upload past graded work from this course: the {unit}s and their human scores. The system grades them rubric-only, compares to the human scores, ranks the criteria where it disagrees more than the raters disagree with each other, and writes notes for those. The notes then feed every AI grading run on this assignment.
      </p>
      <div className="block">
        <label className="dropzone">
          <input type="file" accept=".zip" multiple={replay} onChange={e => setFiles(Array.from(e.target.files || []))} />
          <span>{files.length ? files.map(f => f.name).join(', ') : replay ? 'Drop solutions + instructor feedback here, or click to choose' : 'Drop a .zip of past graded work here, or click to choose'}</span>
          {replay && <span className="small">Demo switch on: files are listed but not parsed; metadata comes from the pre-run file.</span>}
          {!replay && <span className="small">Live: the zip needs scores.csv (id, then c_&lt;criterion&gt; and m_&lt;criterion&gt; or a single &lt;criterion&gt; column) and essays/&lt;id&gt;.txt. Build one with: python backend/argrewrite.py export-upload --chunks 1 --out data/uploads/chunk1.zip</span>}
        </label>
        <button className="primary narrow" disabled={running} onClick={launch}>{running ? 'Calibrating…' : 'Launch calibration'}</button>
        {replay && !a.prerun?.metadata && (
          <p className="small">No pre-run metadata file exists at backend/metadata/{aid}.json. Replay will report that.</p>
        )}
      </div>
      {step >= 0 && (
        <ol className="steps">
          {STEPS.map((s, i) => (
            <li key={s} className={i < step ? 'done' : i === step && running ? 'active' : ''}>
              {s}
              {!replay && running && i === 1 && <span className="small"> · grading every uploaded {unit}, {elapsed}s elapsed, expect a few minutes</span>}
            </li>
          ))}
        </ol>
      )}
      <ErrorBox msg={error} />
      {done && (
        <div className="notice ok">
          <p><b>Calibration saved.</b> {done.notes.length} notes and {done.anchors.length} anchors now feed the aligned grader on this assignment.</p>
          {done.log && done.log.length > 0 && <pre className="log">{done.log.join('\n')}</pre>}
          {done.report && <CalibrationReportView report={done.report} unit={unit} max={(a.rubric || []).reduce((s, r) => s + r.max, 0)} />}
          <p className="small">
            Review them under <a href={href('assignments', aid, 'metadata')}>Metadata</a>, try one {unit} in <a href={href('assignments', aid, 'compare')}>Compare graders</a>, or run <a href={href('assignments', aid, 'start')}>Start AI grading</a>.
          </p>
        </div>
      )}
    </>
  );
}
