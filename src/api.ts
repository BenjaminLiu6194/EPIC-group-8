// Typed wrappers over the Flask API. Every call returns parsed JSON or throws an Error with the server's message.

export type RubricItem = { id: string; label: string; min?: number; max: number; levels?: Record<string, string> };
export type GraderResult = {
  total: number;
  items: { id: string; score: number; explanation: string }[];
  feedback: string;
  usedMetadata: string[];
  feedbackItems?: Record<string, string>; // student-facing feedback per rubric item, live paths only
  studentFeedback?: string;
  feedbackError?: string;
};
export type GraderSlot = GraderResult | { error: string } | null | undefined;
export type Comparison = { basic: GraderSlot; aligned: GraderSlot; mode?: string; gradedAt?: string; metadataUsed?: boolean };
export type HumanScores = {
  c: Record<string, number>;
  m: Record<string, number>;
  mean: Record<string, number>;
  totals: { c: number; m: number; mean: number };
};
export type Question = {
  id: string;
  title: string;
  prompt: string;
  reference: string;
  rubric: RubricItem[];
  metadata: { id: string; note: string; evidence?: string }[];
  examples: { response: string }[];
};
export type AssignmentSummary = {
  id: string;
  title: string;
  kind: 'questions' | 'argrewrite';
  description: string;
  due: string;
  settings: Record<string, string | boolean>;
  dataAvailable: boolean;
  submitted: number;
  graded: number;
  hasMetadata: boolean;
  status: string;
};
export type Course = {
  course: { title: string; code: string; term: string; instructor: string };
  assignments: AssignmentSummary[];
  credentials: boolean;
  model: string;
};
export type Assignment = AssignmentSummary & {
  prompt?: string;
  promptNote?: string;
  rubricNote?: string;
  rubric?: RubricItem[];
  reference?: string[];
  questions?: Question[];
  gradedCount: number;
  prerun: { metadata: boolean; results: boolean };
};
export type Row = {
  id: string;
  name: string;
  label: string;
  submittedAt: string;
  human: { c: number; m: number; mean: number } | null;
  ai: { gradedAt?: string; mode?: string; basic: { total?: number; error?: string } | null; aligned: { total?: number; error?: string } | null } | null;
};
export type Submission = {
  id: string;
  name: string;
  text: string;
  human: HumanScores | null;
  feedback: { strengths: string[]; improvements: string[] } | null;
  result: Comparison | null;
  questionId?: string;
  rubric?: RubricItem[];
  prompt?: string;
  reference?: string;
};
export type Note = { id: string; criterion?: string | null; note: string; evidence?: string; round?: number; questionId?: string };
export type Anchor = { id: string; criterion?: string; score: number; writer: number; draft?: number; excerpt: string; comment?: string };
export type Metadata = { notes: Note[]; anchors: Anchor[]; generatedFrom?: Record<string, unknown> | null; droppedAnchors?: number; source?: string; log?: string[] };

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...init });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((data as { error?: string }).error || `Request failed (${r.status})`);
  return data as T;
}
const post = <T,>(url: string, body: unknown, method = 'POST') => call<T>(url, { method, body: JSON.stringify(body) });

export const api = {
  course: () => call<Course>('/api/course'),
  assignment: (aid: string) => call<Assignment>(`/api/assignments/${aid}`),
  submissions: (aid: string) => call<Row[]>(`/api/assignments/${aid}/submissions`),
  submission: (aid: string, sid: string) => call<Submission>(`/api/assignments/${aid}/submissions/${sid}`),
  metadata: (aid: string) => call<Metadata>(`/api/assignments/${aid}/metadata`),
  putMetadata: (aid: string, md: { notes: Note[]; anchors: unknown[] }) => post<Metadata>(`/api/assignments/${aid}/metadata`, md, 'PUT'),
  results: (aid: string) => call<Record<string, Comparison>>(`/api/assignments/${aid}/results`),
  gradeOne: (aid: string, sid: string) => post<Comparison & { id: string }>(`/api/assignments/${aid}/grade`, { submissionId: sid }),
  gradeAll: (aid: string, replay: boolean) =>
    post<{ mode: string; results: Record<string, Comparison>; summary?: unknown }>(`/api/assignments/${aid}/grade`, { all: true, replay }),
  compare: (aid: string, body: { submissionId?: string; response?: string; questionId?: string }) =>
    post<Comparison & { human: HumanScores | null }>(`/api/assignments/${aid}/compare`, body),
  compareLegacy: (questionId: string, response: string) => post<Comparison>('/api/compare', { questionId, response }),
  calibrate: (aid: string, replay: boolean, files: string[]) =>
    post<{ steps: string[]; metadata: Metadata }>(`/api/assignments/${aid}/calibrate`, { replay, files }),
  calibrateLive: async (aid: string, file: File) => {
    const form = new FormData();
    form.append('file', file);
    const r = await fetch(`/api/assignments/${aid}/calibrate`, { method: 'POST', body: form });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error((data as { error?: string }).error || `Request failed (${r.status})`);
    return data as { steps: string[]; metadata: Metadata; mode: string };
  },
  reset: (aid: string) => call<{ ok: boolean }>(`/api/assignments/${aid}/state`, { method: 'DELETE' }),
};

export const isError = (s: GraderSlot): s is { error: string } => !!s && 'error' in s;
export const fmtDate = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
