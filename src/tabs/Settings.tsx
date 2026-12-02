import React, { useState } from 'react';
import { Assignment } from '../api';

export default function Settings({ a }: { a: Assignment }) {
  const [due, setDue] = useState(a.due.slice(0, 16));
  const [late, setLate] = useState(String(a.settings.latePolicy ?? ''));
  const [anon, setAnon] = useState(Boolean(a.settings.anonymousGrading));
  const [released, setReleased] = useState(Boolean(a.settings.released));
  const [saved, setSaved] = useState(false);
  return (
    <>
      <h1>Assignment settings</h1>
      <p className="small">Mocked. Values live in this page only and are not sent to the server.</p>
      <form
        className="form"
        onSubmit={e => {
          e.preventDefault();
          setSaved(true);
        }}
      >
        <label>
          Due date
          <input type="datetime-local" value={due} onChange={e => setDue(e.target.value)} />
        </label>
        <label>
          Late policy
          <input value={late} onChange={e => setLate(e.target.value)} />
        </label>
        <label className="check">
          <input type="checkbox" checked={anon} onChange={e => setAnon(e.target.checked)} /> Anonymous grading
        </label>
        <label className="check">
          <input type="checkbox" checked={released} onChange={e => setReleased(e.target.checked)} /> Grades released to students
        </label>
        <button className="primary narrow" type="submit">
          Save
        </button>
        {saved && <p className="small">Saved locally.</p>}
      </form>
    </>
  );
}
