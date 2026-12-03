import React from 'react';
import { Assignment, api, isError } from '../api';
import { href } from '../router';
import { CalibrationReportView, ErrorBox, Loading, useAsync } from '../ui';

// Readable provenance line from the pipeline's generatedFrom block.
function provenance(g: Record<string, unknown>): string {
  const parts: string[] = [];
  if (g.model) parts.push(`written by ${String(g.model)}`);
  if (g.date) parts.push(`on ${String(g.date).slice(0, 10)}`);
  const chunks = g.chunks as unknown[] | undefined;
  if (chunks?.length) parts.push(chunks[0] === 'upload' ? 'from an uploaded set' : `from training chunk${chunks.length > 1 ? 's' : ''} ${chunks.join(', ')}`);
  if (g.uploadedEssays) parts.push(`${String(g.uploadedEssays)} uploaded`);
  const targets = g.targets as string[] | undefined;
  if (targets?.length) parts.push(`targets: ${targets.join(', ')}`);
  const revisions = g.revisions as { round: number; targets: string[] }[] | undefined;
  if (revisions?.length) parts.push(`revised in round ${revisions.map(r => r.round).join(', ')}`);
  return parts.join(', ');
}

export default function Metadata({ a }: { a: Assignment }) {
  const { data: md, error, loading } = useAsync(() => api.metadata(a.id), [a.id, a.hasMetadata]);
  const { data: results } = useAsync(() => api.results(a.id), [a.id, a.gradedCount]);
  const gradedAligned = Object.values(results || {}).map(r => r.aligned).filter(s => s && !isError(s));
  const usage = (id: string) => gradedAligned.filter(s => s && !isError(s) && s.usedMetadata.includes(id)).length;
  const criteria = (a.rubric || []).map(r => ({ id: r.id, label: r.label }));
  const keyOf = (x: { criterion?: string | null }) => x.criterion || '';
  return (
    <>
      <h1>Metadata</h1>
      <p className="small">What the aligned grader reads in addition to the rubric. Notes are plain sentences about how course staff applied the rubric; anchors are scored excerpts from past {a.unit || 'submission'}s.</p>
      <ErrorBox msg={error} />
      {loading && <Loading />}
      {md && !md.notes.length && !md.anchors.length && !(md.referenceEdits || []).length && (
        <div className="notice">
          <p><b>No calibration metadata yet.</b> Run <a href={href('assignments', a.id, 'calibrate')}>Calibrate</a> to derive it from past graded work.</p>
        </div>
      )}
      {md && (md.notes.length > 0 || md.anchors.length > 0 || (md.referenceEdits || []).length > 0) && (
        <>
          <p className="small">
            {md.notes.length} notes · {md.anchors.length} anchors{md.referenceEdits?.length ? ` · ${md.referenceEdits.length} accepted-answer edits` : ''}{md.droppedAnchors ? ` (${md.droppedAnchors} anchors dropped: essay text not found under data/)` : ''}
            {md.generatedFrom ? ` · ${provenance(md.generatedFrom)}` : md.source ? ` · from ${md.source}` : ''}
            {gradedAligned.length ? ` · usage counted over ${gradedAligned.length} aligned results` : ''}
          </p>
          {criteria.map(c => {
            const notes = md.notes.filter(n => keyOf(n) === c.id);
            const anchors = md.anchors.filter(x => keyOf(x) === c.id);
            const edits = (md.referenceEdits || []).filter(e => e.criterion === c.id);
            if (!notes.length && !anchors.length && !edits.length) return null;
            return (
              <div className="block" key={c.id}>
                <h3>{c.label}</h3>
                {notes.map(n => (
                  <div className="note" key={n.id}>
                    <p>{n.note}</p>
                    <p className="small">
                      {n.id}{n.round ? ` · round ${n.round}` : ''}{n.evidence ? ` · ${n.evidence}` : ''}{gradedAligned.length ? ` · applied in ${usage(n.id)} of ${gradedAligned.length}` : ''}
                    </p>
                  </div>
                ))}
                {(md.referenceEdits || []).filter(e => e.criterion === c.id).map(e => (
                  <div className="note" key={e.id}>
                    <p className="eyebrow">ACCEPTED ANSWER{e.round ? ` · ROUND ${e.round}` : ''}</p>
                    <div className="feedbackbox"><p>{e.text}</p></div>
                    {e.original && <p className="small">Original reference: {e.original}</p>}
                  </div>
                ))}
                {anchors.map(x => (
                  <div className="note anchor" key={x.id}>
                    <p className="eyebrow">ANCHOR · HUMAN SCORE {x.score}</p>
                    <blockquote>{x.excerpt}</blockquote>
                    <p className="small">{x.id}{x.comment ? ` · ${x.comment}` : ''}{gradedAligned.length ? ` · applied in ${usage(x.id)} of ${gradedAligned.length}` : ''}</p>
                  </div>
                ))}
              </div>
            );
          })}
          {md.notes.filter(n => !criteria.some(c => c.id === keyOf(n))).map(n => (
            <div className="note" key={n.id}><p>{n.note}</p><p className="small">{n.id} · unassigned criterion</p></div>
          ))}
          {md.report && <div className="block"><CalibrationReportView report={md.report} unit={a.unit || 'submission'} max={(a.rubric || []).reduce((s, r) => s + r.max, 0)} /></div>}
        </>
      )}
    </>
  );
}
