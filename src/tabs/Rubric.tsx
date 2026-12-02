import React from 'react';
import { Assignment } from '../api';
import { maxTotal } from '../ui';

export default function Rubric({ a }: { a: Assignment }) {
  const rubric = a.rubric || [];
  const levels = ['4', '3', '2', '1'];
  return (
    <>
      <h1>Rubric</h1>
      <p>Total out of {maxTotal(rubric)}.</p>
      {a.prompt && (
        <div className="block">
          <p className="eyebrow">WRITING PROMPT</p>
          <p>{a.prompt}</p>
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
    </>
  );
}
