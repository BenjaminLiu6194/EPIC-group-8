# CourseAligned

Research prototype for aligning AI grading with a course's own history of human grading. A React frontend and a Flask backend present a small course with two assignments. Inside each assignment, two graders can be compared side by side on the same student response: a rubric-only baseline, and an aligned grader that also receives human-readable notes about how course staff applied the rubric in the past.

The first assignment is a synthetic short-answer quiz. The second is the ArgRewrite essay corpus, which has real human scores, so the AI can be measured against them. Offline demo paths illustrate behavior and are not measured accuracy results. See `TODO.md` for the product spec and `experiments.md` for what has been tested and what is planned.

## Repository layout

```
backend/            Flask API and grading logic
  app.py            course, assignment, submission, metadata, and grading routes; Claude grader
  argrewrite.py     ArgRewrite loader, seeded split, fake-name roster (CLI)
  experiment.py     grade a chunk or the test set and compute agreement metrics (CLI)
  calibrate.py      alignment pipeline: write metadata notes and anchors from a graded run (CLI)
  course.json       course, two assignment definitions (prompt, rubric with levels), roster
  split.json        seeded 80/20 writer split with three training chunks
  questions.json    synthetic quiz fixtures (questions, rubrics, metadata notes)
  metadata/         pre-run calibration metadata per assignment (produced by experiments)
  results/          pre-run grading results per assignment (produced by experiments)
  test_app.py       unit tests (run without an API key and without data/)
  requirements.txt  Python dependencies
  .env.example      template for backend/.env
src/                React frontend (Vite): pages/, tabs/, hash router, no extra dependencies
Context/            team charter and technical scoping documents
data/               datasets and app state, gitignored, see "Datasets" below
TODO.md             product spec and task list
DEMO.md             checklist for running a fresh demo
experiments.md      experiment log and plan
```

## Prerequisites

- Conda (Miniconda or Anaconda)
- Node.js 18 or newer with npm
- An Anthropic API key for live grading. The offline demo works without one.

## Environment setup

From the repository root.

**1. Python backend**

```sh
conda create -n coursealigned python=3.12
conda activate coursealigned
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
conda activate coursealigned
python backend/app.py
```

Frontend:

```sh
npm run dev
```

Set `BACKEND_PORT` to proxy the frontend to a backend on another port, for example `BACKEND_PORT=5002 npm run dev -- --port 5174`.

Open http://127.0.0.1:5173. The course home lists two assignments. Each assignment page has a tab sidebar: Rubric, Reference solutions, Grade (student catalog and per-student detail), Settings, and under AI grading: Start AI grading, Compare graders, Metadata, Settings, Calibrate.

A small **demo switch** sits bottom right. When on, Calibrate and Start AI grading replay pre-run files from `backend/metadata/` and `backend/results/` instead of calling the model. When off, Calibrate takes a zip of past graded work, grades it rubric-only, and runs the alignment pipeline live (a few minutes for 23 essays), and Start AI grading grades the roster live. Compare graders and the per-student Regrade live button always call the model and also write student-facing feedback under each rubric grade.

To build an upload for live calibration from a training chunk (real essays, keep under `data/`):

```sh
python backend/argrewrite.py export-upload --chunks 1 --out data/uploads/chunk1.zip
```

The zip format is `scores.csv` with an `id` column plus either `c_<criterion>` and `m_<criterion>` columns or a single `<criterion>` column per rubric item, and `essays/<id>.txt`.

- **Without an API key**, replay paths work; live paths return a clear message. On the quiz, Compare graders still returns a hard-coded "Offline demo" result for the prepared example.
- **With an API key**, any response is graded live by both graders.
- **Without the ArgRewrite data**, the quiz works fully and the essay assignment explains how to download the data.

App state (saved metadata, AI results) is written to `data/state/<assignment>.json`, gitignored. Delete it, or use "Reset demo state" on the Start AI grading tab, to start over.

Never enter sensitive student information in this demo.

## API

Grader results have `total`, `items` (one per rubric item with `score` and `explanation`), `feedback`, and `usedMetadata`. A grader that fails returns `{error}` in its slot without affecting the other.

- `GET /api/course` course, assignments with submitted and graded counts, whether credentials are present.
- `GET /api/assignments/<id>` assignment definition including rubric with `min`, `max`, and level descriptors.
- `GET /api/assignments/<id>/submissions` catalog rows; `GET .../submissions/<sid>` one submission with text, human scores, expert feedback, saved AI result.
- `POST /api/assignments/<id>/grade` with `{submissionId}` grades one student live; with `{all: true, replay: true}` loads `backend/results/<id>.json`; with `{all: true}` grades the roster live.
- `POST /api/assignments/<id>/compare` with `{submissionId}` or `{response}` (plus `questionId` for the quiz) runs both graders without saving.
- `GET` / `PUT /api/assignments/<id>/metadata` read or replace the saved calibration metadata. `POST .../calibrate` with JSON `{replay: true}` loads `backend/metadata/<id>.json`; as multipart form data with a `file` zip it calibrates live.
- `GET /api/assignments/<id>/results` saved AI results; `DELETE /api/assignments/<id>/state` resets them.
- `GET /api/questions` and `POST /api/compare` are the original quiz routes and still work.

## Tests

Backend unit tests run in offline demo mode and make no network calls:

```sh
conda activate coursealigned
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
                                   (Draft3 files lack the draft3_ prefix; the loader handles both)
  meta-data/Scores/scores.xlsx     one row per draft; columns writer, draft, essay, then
                                   c_* and m_* criterion scores for the two raters
  meta-data/ExpertFeedback/        feedback_<id>.docx, draft 1 only
  annotations/A|B|C|D/12|23/       sentence-level revision spreadsheets by interface condition
  meta-data/Surveys/               pre and post surveys (not needed for grading)
  readme.txt, LICENSE.md
```

Score criteria, each on a 1 to 4 scale: prompt, thesis, claim, evidence, reasoning, organization, rebuttal, precision, fluency, conventions. Total out of 40.

Essays are real student writing. Keep them out of slides, shared docs, and git.

#### Reconstructed rubric and prompt

The dataset ships the ten criterion names and the raters' scores, but not the rubric text that defines each score level, and not the writing prompt. Both were reconstructed and live in `backend/course.json`, marked with `rubricNote` and `promptNote`.

How: the expert feedback documents are written from the rubric, so the same sentences recur across students ("You responded to all parts of the prompt, and the entire essay is focused on the prompt"; "Your essay included a rebuttal in the form of a brief acknowledgment of a different point of view"). Those recurring sentences were collected, assigned to a score level by their wording, and rewritten as descriptors. Levels the feedback never used, mostly the 1s and some 2s, were written by hand to complete the scale. The prompt wording was inferred the same way and from the papers.

What it means for the results: the rubric-only baseline is graded against this reconstruction, not the course's original rubric text, which is unavailable. Some of the baseline's leniency may come from descriptors that read more generously than the raters applied them. The aligned grader sees the same reconstruction plus the calibration notes, so the comparison between the two graders is fair, but the absolute baseline number should be read with this in mind.

#### Split and roster

`backend/split.json` is committed. It was generated with:

```sh
python backend/argrewrite.py split --seed 17200
```

That writes an 80/20 split by writer (69 train in three chunks of 23, 17 test) and fills the fake-name roster in `course.json`. Regenerating with `--force` changes which writers are held out, so do not do it after any result has been logged. Other useful commands: `python backend/argrewrite.py summary` and `python backend/argrewrite.py show <writer>`.

#### Running an experiment

```sh
python backend/experiment.py grade --chunk 1 --name baseline-chunk1
python backend/experiment.py grade --chunk 2 --name round1-chunk2 --metadata backend/metadata/essay-1.json --both
python backend/experiment.py metrics data/runs/baseline-chunk1
python backend/experiment.py disagreements data/runs/baseline-chunk1
```

Each essay is one model call. Raw outputs land in `data/runs/<name>/` and are gitignored; log the numbers in `experiments.md`. Rerunning the same command resumes and retries only failed essays.

#### Generating metadata (the alignment pipeline)

```sh
python backend/calibrate.py generate --run data/runs/baseline-chunk1 --out backend/metadata/essay-1.json
python backend/calibrate.py revise --run data/runs/round1-chunk2 --metadata backend/metadata/essay-1.json --out backend/metadata/essay-1.json
```

`generate` ranks criteria by how much the AI's error exceeds the human-human error, writes a course-norms note from the score distribution in code, and makes one model call per target criterion to write a convention note and pick anchor quotes, which are then located in the essays. `revise` does the same against a run that already used the metadata. Add `--dry` to see targets and payload sizes without calling the model. `backend/metadata/essay-1-hand.json` is a hand-written comparison arm.

Other candidate datasets are listed in `experiments.md`.
