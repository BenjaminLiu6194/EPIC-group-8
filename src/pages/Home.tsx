import React from 'react';
import { api, fmtDate } from '../api';
import { href } from '../router';
import { Chip, ErrorBox, Loading, useAsync } from '../ui';

export default function Home() {
  const { data, error, loading } = useAsync(() => api.course(), []);
  return (
    <main className="course">
      {error && <ErrorBox msg={`${error}. Is the Flask server running on port 5001?`} />}
      {loading && <Loading />}
      {data && (
        <>
          <div className="coursehead">
            <div>
              <p className="eyebrow">
                {data.course.code} · {data.course.term}
              </p>
              <h1>{data.course.title}</h1>
              <p className="small">
                {data.course.instructor} · {data.credentials ? `Live grading enabled (${data.model})` : 'No API key: offline demo paths only'}
              </p>
            </div>
          </div>
          <h2 className="sectionhead">Assignments</h2>
          <div className="cardgrid">
            {data.assignments.map(a => (
              <a key={a.id} className="card" href={href('assignments', a.id)}>
                <div className="cardtop">
                  <Chip kind={a.status === 'Released' ? 'ok' : a.status === 'AI graded' ? 'info' : ''}>{a.status}</Chip>
                  {!a.dataAvailable && <Chip kind="warn">Dataset not downloaded</Chip>}
                  {a.hasMetadata && <Chip kind="info">Calibrated</Chip>}
                </div>
                <h3>{a.title}</h3>
                <p className="small">{a.description}</p>
                <p className="cardmeta">
                  Due {fmtDate(a.due)} · {a.submitted} submitted · {a.graded} AI graded
                </p>
              </a>
            ))}
          </div>
        </>
      )}
    </main>
  );
}
