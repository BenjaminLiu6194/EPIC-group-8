import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import { useHash, href } from './router';
import { DemoContext } from './ui';
import Home from './pages/Home';
import AssignmentPage from './pages/Assignment';

function App() {
  const parts = useHash();
  const [replay, setReplayState] = useState(() => {
    try {
      return localStorage.getItem('demo.replay') !== 'off';
    } catch {
      return true;
    }
  });
  const setReplay = (v: boolean) => {
    setReplayState(v);
    try {
      localStorage.setItem('demo.replay', v ? 'on' : 'off');
    } catch {
      /* ignore */
    }
  };
  const page =
    parts[0] === 'assignments' && parts[1] ? <AssignmentPage aid={parts[1]} tab={parts[2] || 'rubric'} rest={parts.slice(3)} /> : <Home />;
  return (
    <DemoContext.Provider value={{ replay, setReplay }}>
      <header>
        <a href={href()} className="brand">
          <strong>◈ CourseAligned</strong>
        </a>
        <span>RESEARCH PROTOTYPE</span>
      </header>
      {page}
      <footer>
        Benjamin Liu · Brady Gho · Daniel Guo · Daniel Mai<span>Human-readable alignment. Instructor accountability.</span>
      </footer>
    </DemoContext.Provider>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
