// Minimal hash router. URLs look like #/assignments/essay-1/grade/42.
import React, { useEffect, useState } from 'react';

export function useHash(): string[] {
  const read = () => window.location.hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  const [parts, setParts] = useState<string[]>(read);
  useEffect(() => {
    const onChange = () => setParts(read());
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);
  return parts;
}

export const href = (...parts: (string | number)[]) => '#/' + parts.join('/');
export const navigate = (...parts: (string | number)[]) => {
  window.location.hash = href(...parts);
};

export function Link({ to, className, children }: { to: string; className?: string; children: React.ReactNode }) {
  return (
    <a href={to} className={className}>
      {children}
    </a>
  );
}
