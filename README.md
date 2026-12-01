# CourseAligned

Research prototype for aligning AI grading with a course's own history of human grading. A React frontend and a Flask backend compare two graders side by side on the same student response: a rubric-only baseline, and an aligned grader that also receives human-readable notes about how course staff applied the rubric in the past.

All questions, conventions, and cached scores in `backend/questions.json` are synthetic. Cached comparisons illustrate behavior and are not measured accuracy results. No submissions are persisted. See `experiments.md` for what has been tested and what is planned.

## Repository layout

```
backend/            Flask API and grading logic
  app.py            /api/questions and /api/compare, Claude grader
  questions.json    synthetic demo fixtures (questions, rubrics, metadata notes)
  test_app.py       unit tests (run without an API key)
  requirements.txt  Python dependencies
  .env.example      template for backend/.env
src/                React frontend (Vite)
Context/            team charter and technical scoping documents
data/               datasets, gitignored, see "Datasets" below
experiments.md      experiment log and plan
```

## Prerequisites

- Python 3.10 or newer (developed on 3.12)
- Node.js 18 or newer with npm
- An Anthropic API key for live grading. The cached demo works without one.

## Environment setup

From the repository root.

**1. Python backend**

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

**2. Frontend**

```sh
npm install
```

**3. API key**

```sh
cp backend/.env.example backend/.env
```

Edit `backend/.env` and set `ANTHROPIC_API_KEY`. The grading model defaults to `claude-opus-5-5`; override with `ANTHROPIC_MODEL` if needed. `backend/.env` is gitignored. Never commit it.

## Running the app

Two terminals, both from the repository root.

Backend:

```sh
source .venv/bin/activate
python backend/app.py
```

Frontend:

```sh
npm run dev
```

Open http://127.0.0.1:5173. Choose a question, load the prepared example or type a response, and press "Compare graders".

- **Without an API key**, only the prepared example works and the backend returns a cached, hand-written comparison labeled "Cached illustration".
- **With an API key**, any response is sent to Anthropic twice, once per grader, and the cards show live scores, per-item explanations, feedback, and which metadata notes the aligned grader applied.

Never enter sensitive student information in this demo.

## API

- `GET /api/questions` returns the fixtures.
- `POST /api/compare` with `{questionId, response}` returns `{mode, basic, aligned}`. Each grader result has `total`, `items` (one per rubric item with `score` and `explanation`), `feedback`, and `usedMetadata`. A grader that fails returns `{error}` in its slot without affecting the other.

## Tests

Backend unit tests run in cached mode and make no network calls:

```sh
source .venv/bin/activate
python -m unittest discover -s backend
```

Frontend build check:

```sh
npm run build
```

## Datasets

Datasets live under `data/`, which is gitignored. Each dataset gets its own subfolder. Do not commit raw data, and keep downloaded archives separate from code.

### ArgRewrite V.2

Real argumentative essays by 86 university students, three drafts each, with per-criterion scores from two human raters and expert instructor feedback on the first draft. License CC BY 4.0. Cite Kashefi et al. 2022, "ArgRewrite V.2: an annotated argumentative revisions corpus," Language Resources & Evaluation.

The archive link on GitHub returns an HTML page instead of the zip, so clone the repository and copy the already-unpacked folders:

```sh
mkdir -p data/argrewrite
git clone --depth 1 https://github.com/omidkashefi/ArgRewrite.git /tmp/argrewrite-clone
cp -R /tmp/argrewrite-clone/dataset/essays \
      /tmp/argrewrite-clone/dataset/annotations \
      /tmp/argrewrite-clone/dataset/meta-data \
      /tmp/argrewrite-clone/dataset/readme.txt \
      /tmp/argrewrite-clone/LICENSE.md \
      data/argrewrite/
rm -rf /tmp/argrewrite-clone
```

Resulting layout:

```
data/argrewrite/
  essays/Draft1|Draft2|Draft3/     86 .txt essays per draft, named draft<N>_2018argrewrite_<id>.txt
  meta-data/Scores/scores.xlsx     one row per draft; columns writer, draft, essay, then
                                   c_* and m_* criterion scores for the two raters
  meta-data/ExpertFeedback/        feedback_<id>.docx, draft 1 only
  annotations/A|B|C|D/12|23/       sentence-level revision spreadsheets by interface condition
  meta-data/Surveys/               pre and post surveys (not needed for grading)
  readme.txt, LICENSE.md
```

Score criteria, each on a 1 to 4 scale: prompt, thesis, claim, evidence, reasoning, organization, rebuttal, precision, fluency, conventions. Total out of 40.

Essays are real student writing. Keep them out of slides, shared docs, and git.

### Planned

The train, validation, and test split is not generated yet. The plan is 80/10/10 by writer, so all drafts from one student fall in the same bucket. The split manifest and a loader script will live under `backend/` and be documented here when added. Other candidate datasets are listed in `experiments.md`.

## Notes on the grader

The backend calls the Anthropic Messages API with a JSON schema so responses are always well-formed. Thinking is adaptive at `medium` effort. If the model declines a request, the API retries on Anthropic's default fallback model inside the same call; if the whole chain declines, the card shows an explanatory error. Alignment notes are authored fixtures for now; automatic optimization and held-out evaluation are future work tracked in `experiments.md`.
