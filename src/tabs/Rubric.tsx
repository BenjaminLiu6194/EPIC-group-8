import React from 'react';
import { Assignment } from '../api';
import { maxTotal } from '../ui';

export default function Rubric({ a }: { a: Assignment }) {
  if (a.kind === 'questions') {
    return (
      <>
        <h1>Rubric</h1>
        <p className="small">Each question is scored on two items. Reference solutions are on the next tab.</p>
        {a.questions?.map(q => (
          <div className="block" key={q.id}>
            <h3>{q.title}</h3>
            <p>{q.prompt}</p>
            <table className="rubric">
              <tbody>
                {q.rubric.map(r => (
                  <tr key={r.id}>
                    <td>{r.label}</td>
                    <td className="num">{r.max} pts</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </>
    );
  }
  const rubric = a.rubric || [];
  const levels = ['4', '3', '2', '1'];
  return (
    <>
      <h1>Rubric</h1>
      <p>
        {rubric.length} criteria, each scored 1 to 4. Total out of {maxTotal(rubric)}.
      </p>
      {a.prompt && (
        <div className="block">
          <p className="eyebrow">WRITING PROMPT</p>
          <p>{a.prompt}</p>
          {a.promptNote && <p className="small">{a.promptNote}</p>}
        </div>
      )}
      <table className="rubric levels">
        <thead>
          <tr>
            <th>Criterion</th>
            {levels.map(l => (
              <th key={l}>{l}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rubric.map(r => (
            <tr key={r.id}>
              <td>
                <b>{r.label}</b>
              </td>
              {levels.map(l => (
                <td key={l} className="level">
                  {r.levels?.[l]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {a.rubricNote && <p className="small">{a.rubricNote}</p>}
    </>
  );
}
