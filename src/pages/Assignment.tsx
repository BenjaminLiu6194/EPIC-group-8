import React from 'react';
import { api } from '../api';
import { href } from '../router';
import { DemoSwitch, ErrorBox, Loading, useAsync } from '../ui';
import Rubric from '../tabs/Rubric';
import Reference from '../tabs/Reference';
import Grade from '../tabs/Grade';
import Settings from '../tabs/Settings';
import Compare from '../tabs/Compare';
import StartGrading from '../tabs/StartGrading';
import Metadata from '../tabs/Metadata';
import AISettings from '../tabs/AISettings';
import Calibrate from '../tabs/Calibrate';

const TABS: { group: string; items: { id: string; label: string }[] }[] = [
  { group: 'Assignment', items: [{ id: 'rubric', label: 'Rubric' }, { id: 'reference', label: 'Reference solutions' }, { id: 'grade', label: 'Grade' }, { id: 'settings', label: 'Settings' }] },
  { group: 'AI grading', items: [{ id: 'start', label: 'Start AI grading' }, { id: 'compare', label: 'Compare graders' }, { id: 'metadata', label: 'Metadata' }, { id: 'ai-settings', label: 'Settings' }, { id: 'calibrate', label: 'Calibrate' }] },
];

export default function AssignmentPage({ aid, tab, rest }: { aid: string; tab: string; rest: string[] }) {
  const { data: a, error, loading, reload } = useAsync(() => api.assignment(aid), [aid]);
  const common = { aid, reload };
  let body: React.ReactNode = null;
  if (a) {
    switch (tab) {
      case 'rubric': body = <Rubric a={a} />; break;
      case 'reference': body = <Reference a={a} />; break;
      case 'grade': body = <Grade a={a} sid={rest[0]} {...common} />; break;
      case 'settings': body = <Settings a={a} />; break;
      case 'start': body = <StartGrading a={a} {...common} />; break;
      case 'compare': body = <Compare a={a} sid={rest[0]} />; break;
      case 'metadata': body = <Metadata a={a} />; break;
      case 'ai-settings': body = <AISettings a={a} reload={reload} />; break;
      case 'calibrate': body = <Calibrate a={a} {...common} />; break;
      default: body = <ErrorBox msg="Unknown tab" />;
    }
  }
  return (
    <main className="assignment">
      <nav className="crumbs">
        <a href={href()}>Course</a> <span>/</span> <span>{a?.title || aid}</span>
      </nav>
      {error && <ErrorBox msg={error} />}
      {loading && !a && <Loading />}
      {a && (
        <div className="assignmentbody">
          <aside className="sidebar">
            {TABS.map(g => (
              <div key={g.group}>
                <p className="eyebrow">{g.group.toUpperCase()}</p>
                {g.items.map(t => (
                  <a key={t.id} href={href('assignments', aid, t.id)} className={`tab ${tab === t.id ? 'active' : ''}`}>
                    {t.label}
                    {t.id === 'metadata' && a.hasMetadata && <span className="dot" title="Calibration metadata present" />}
                  </a>
                ))}
              </div>
            ))}
          </aside>
          <section className="tabbody">{body}</section>
        </div>
      )}
      <DemoSwitch />
    </main>
  );
}
