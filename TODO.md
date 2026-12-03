# TODO: course-shaped demo

Spec for turning the single-page comparison prototype into a small course site that an instructor would recognize. Everything the instructor sees should look like a grading product; the research comparison lives inside it. Check items off here and log any run that produces a number in `experiments.md`.

## Scope

One course, two assignments. The synthetic quiz that was assignment 1 was removed on 2026-12-01 and replaced on 2026-12-02 by a real short-answer homework from the Mohler dataset (ten homeworks exist; one is shown, the rest are hidden but served). The rows below are kept as the record of the original scope.

| # | Assignment | Source | Purpose |
|---|---|---|---|
| 1 | Short-answer homework | Mohler short-answer corpus, `data/mohler/` | Real CS homework with reference answers and two graders. Exercises reference-answer edits as a metadata form. Replaced the synthetic quiz. |
| 2 | Argumentative essay, draft 1 | ArgRewrite V.2 held-out writers from `data/argrewrite/` | The real one. Human scores exist, so the AI can be compared to them. |

The dataset ships essays, scores, and feedback but not the writing prompt or the rubric descriptors. The essays argue for or against self-driving cars. The prompt wording and the one-line descriptor for each of the ten criteria at each score level have to be reconstructed from Kashefi et al. 2022 and written into `course.json` by hand before the grader can run on assignment 2. That is task 2b.

Assignment 2 is the demo path. Assignment 1 exists so the course does not look like a one-assignment shell, and it can be mostly static.

## Navigation

```
Course home
  Assignment card x2
    Assignment page (left tab sidebar)
      Rubric
      Reference solutions
      Grade  ->  student catalog  ->  student detail
      Settings
      ----
      AI grading
        Start AI grading
        Compare graders   (the current comparison page)
        Metadata
        Settings
        Calibrate
```

Routing is a small hash router in `src/router.tsx` (URLs like `#/assignments/essay-1/grade/42`), chosen over `react-router-dom` to avoid a new dependency. Pages live in `src/pages/`, tabs in `src/tabs/`, API types and calls in `src/api.ts`.

## Pages

### Course home

- Course title, term, instructor (mocked).
- One card per assignment: title, due date, submitted count out of roster size, grading status (Not started / AI graded / Released).
- Clicking a card opens the assignment page.

### Assignment page, instructor tabs

**Rubric.** Criteria with labels, max points, and the descriptor text. For assignment 2 this is the ten ArgRewrite criteria at 1 to 4 each, total 40. Read-only for the demo.

**Reference solutions.** List of template or reference answers with a selector for which one the grader uses. Assignment 1 shows the synthetic reference. Assignment 2 has no reference answer in the dataset, so this tab shows "No reference solution. This assignment is graded against the rubric and calibration metadata." plus the upload control described under Calibrate.

**Grade.** The student catalog: one row per submission with mocked student name, submitted time, human score if released, AI score once graded, and a status chip. Clicking a row opens the student detail.

**Student detail.** One submission as an instructor would grade it: the essay on the left, the rubric on the right with the human score per criterion (two raters, shown as the average with both values on hover) and the AI score and explanation per criterion once graded, plus the AI feedback. A **Regrade live** button calls the API for this one student. A link opens the same student in Compare graders.

**Settings.** Due date, late policy, points, anonymous grading toggle, release toggle. Mocked, stored in component state only. This tab is here so the assignment page reads as a real product. Low priority.

### Assignment page, AI grading tabs

**Compare graders.** The current comparison page, moved here as a tab. Pick a submission from the roster or paste a response; the side-by-side rubric-only versus aligned cards, per-criterion explanations, feedback, and the "how past grading informed this result" panel stay as they are. Adds a third column with the human scores when the submission has them, so the viewer can see which grader landed closer. On live runs each rubric grade also gets a feedback box addressed to the student, from both graders, plus an overall comment; replayed results do not carry it. For assignment 1 the picker lists the three synthetic questions and the response box is editable, which is exactly the app today.

**Start AI grading.** One button, a progress bar over the roster with an ETA, and a summary when done: count graded and the aligned grader's mean, lowest, and highest total. No human comparison here (a real batch has no human scores; decided 2026-12-01); that lives on Compare graders, student detail, and the calibration report. Grades every submission in the catalog with the aligned grader when metadata exists, otherwise with the rubric-only grader, and says which it used.

With the demo switch on, the run is a replay: the ETA starts at about 10 seconds and counts down, rows flip to "graded" one by one, and the scores come from the pre-run results file. With the switch off, the backend grades the roster for real and the ETA is estimated from completed calls. Either way the per-student results land in the same place, so the catalog and student detail do not know which mode produced them.

**Metadata.** The notes the aligned grader receives, in the form the instructor would read them: one card per criterion with the note text and, where present, the anchor examples with their human scores. Includes where each note came from (which calibration round) and how often the grader has applied it. Empty state before calibration: "No calibration metadata yet. Run Calibrate."

**Settings.** Model name, effort level, whether to grade with or without metadata, whether to run the rubric-only comparison alongside. Reads and writes the same values the backend uses so the demo can switch modes without restarting.

**Calibrate.** The instructor uploads past graded work, the system derives metadata from it, and shows a calibration report (signed error, absolute error, weighted kappa, Spearman rho with captions, next to the rater-vs-rater ceiling). See the next section.

## The demo switch

One switch pinned bottom right of the assignment page, labelled **Use pre-run results** with a "demo" tag. It controls the two roster-wide operations only:

| Operation | Switch on | Switch off |
|---|---|---|
| Calibrate | steps animate, metadata read from `backend/metadata/essay-1.json` | uploaded zip is graded rubric-only and run through `calibrate.py` |
| Start AI grading | ~10 second fake ETA, scores read from `backend/results/essay-1.json` | real grading of the roster, ETA from completed calls |
| Compare graders | always live | always live |
| Regrade live | always live | always live |

The switch is a demo control, so it should look like one: small, in a corner, not part of the instructor UI. The two per-student paths stay live regardless so the model is visibly real on demo day without betting the demo on 34 calls.

## Calibration flow

The real pipeline is experiments 2 to 4 in `experiments.md` and takes several model rounds. The demo cannot wait for that, so Calibrate follows the switch above.

1. Instructor drags in "solutions + instructor feedback". For assignment 2 this is a zip or folder of past graded essays, their score sheet, and the expert feedback documents. The upload is accepted and listed regardless of mode. In mock mode the files are not parsed; in live mode they are.
2. Instructor presses **Launch calibration**. A step list animates: load submissions, grade with rubric only, compare to human scores, rank disagreements, write notes, verify on held-back chunk.
3. **Switch on.** Each step completes after a short delay and the result is read from a pre-run file, `backend/metadata/essay-1.json`, produced offline by the real pipeline on the 69 training writers. The disagreement table and notes shown are the real ones.
4. **Switch off.** The backend actually runs the pipeline on the uploaded files. Out of scope until experiments 2 to 4 have run at least once by script.
5. On completion the metadata is saved for the assignment. From that moment the same metadata feeds both the student-detail comparison and Start AI grading, because both call the same backend grader with the same metadata list. There is one metadata store per assignment, not two.

## Roster and the held-out students

The catalog for assignment 2 is the 17 held-out test writers, shown as already submitted with mocked names. My recommendation is to keep all 17 and cut live API calls instead of cutting students:

- The 17 writers get graded by both graders anyway as experiment 5, the final test run. Save those results to `backend/results/essay-1.json` and ship them with the app.
- Start AI grading with the demo switch on replays that file behind the fake ETA. The numbers on screen then match the numbers in the report, and the demo does not depend on 34 model calls finishing on stage.
- Compare graders and the student detail's **Regrade live** button always call the API for one student at a time, so there is a live path in every demo.
- Seventeen rows make the catalog look like a section. Three rows look like a fixture.

If live grading of the whole roster is wanted for a dry run, the backend already runs the two graders in parallel per student; add a small thread pool across students and expect a minute or two.

Essays are real student writing. They may be displayed inside the running app on our machines but must not appear in slides, screenshots that leave the team, or git. The roster file maps writer IDs to fake names and lives in the repo; the essays stay under `data/`.

## Data and files

| File | Committed | Content |
|---|---|---|
| `backend/questions.json` | removed | was the quiz fixture |
| `backend/course.json` | yes | course title; per assignment the prompt, rubric (criterion id, label, descriptor per score level, `min`, `max`), reference solutions if any, settings defaults; roster of fake names keyed by writer ID |
| `backend/split.json` | yes | seeded manifest from experiment 1: train writers in three chunks, test writers |
| `backend/metadata/essay-1.json` | yes | pre-run metadata: notes per criterion, plus anchor examples stored as references (writer ID, draft, character span, human score) rather than essay text. The backend fills in the excerpt text from `data/argrewrite/` at load time, so no student writing is committed. |
| `backend/results/essay-1.json` | yes | both graders' scores and explanations for the 17 test writers, plus the human scores. This is the replay source and is never written by the app. |
| `data/state/<assignment>.json` | no | what the running app has produced: saved metadata after Calibrate, AI results after Start AI grading or Regrade live. Survives a backend restart. Delete it to reset the demo. |
| `data/argrewrite/` | no | essays, scores, feedback |

## Metadata format

Fixed here so the pipeline script, the backend, and the Metadata tab agree. One file per assignment.

```json
{
  "assignment": "argrewrite-d1",
  "generatedFrom": {"split": "backend/split.json", "chunks": [1, 2], "model": "claude-opus-5-5", "date": "2026-12-xx"},
  "notes": [
    {"id": "evidence-1", "criterion": "evidence", "note": "...", "evidence": "why the pipeline wrote it", "round": 1}
  ],
  "anchors": [
    {"id": "evidence-a3", "criterion": "evidence", "score": 3, "writer": 42, "draft": 1, "span": [1180, 1420], "comment": "..."}
  ]
}
```

The grader receives notes as they are and anchors with the span resolved to text. `usedMetadata` in the grader output refers to these ids.

## Behavior without an API key

The dry run has to work on a laptop with no network. With no key set: the demo switch paths (Calibrate, Start AI grading) work fully from the committed files; Compare graders and Regrade live show the existing "Live grading requires ANTHROPIC_API_KEY" message in place of results. With no `data/argrewrite/` folder: assignment 1 works fully, assignment 2 shows a setup message pointing at the README.

## Backend additions

- `GET /api/course` returns `course.json` with submitted counts filled in.
- `GET /api/assignments/<id>/submissions` returns the catalog rows. For assignment 2, reads essays and human scores from `data/` and names from the roster; returns 503 with a clear message if `data/argrewrite/` is missing.
- `GET /api/assignments/<id>/submissions/<sid>` returns one essay with human scores and any saved AI results.
- `POST /api/assignments/<id>/grade` grades one submission or the whole roster. In replay mode returns the saved results; in live mode calls the grader.
- `GET` and `PUT /api/assignments/<id>/metadata` read and replace the metadata store.
- `POST /api/assignments/<id>/calibrate` accepts the upload; with mock on, returns the pre-run file step by step.
- Generalize `grade()` so the rubric comes from the assignment, not from a question fixture. Each criterion carries `min` and `max`; validation and the prompt use both. Assignment 2 is 1 to 4, assignment 1 stays 0 to 3.
- Metadata loader resolves anchor references to excerpt text from `data/argrewrite/`. If the data folder is missing, notes still load and anchors are dropped with a warning.

## Tasks

Owners are suggestions from the charter roles. Reassign freely.

- [x] 1. Routing and shell: course home, assignment page with tab sidebar, empty tab bodies. (frontend)
- [x] 2. Experiment 1 script: loader joining essays, scores, and feedback by writer; seeded split manifest written to `backend/split.json`; roster of fake names in `backend/course.json`. (data)
- [x] 2b. Assignment 2 definition in `course.json`: prompt wording and per-criterion descriptors reconstructed from the ArgRewrite paper, `min` 1 and `max` 4. (data)
- [x] 3. Backend course and submissions endpoints reading from the manifest and `data/`. (grader)
- [x] 4. Rubric, Reference solutions, Grade catalog, Settings tabs wired to the endpoints, with assignment 1 working end to end on the existing fixtures. (frontend)
- [x] 5. Compare graders tab: port the existing comparison UI, add the submission picker and the human column. Then the student detail page with Regrade live. (frontend)
- [x] 6. Generalize `grade()` to assignment rubrics with a 1 to 4 scale; add single and roster grading endpoint with replay mode. (grader)
- [x] 7. Experiments 2 to 4 by script on the training chunks; produce the metadata file. (grader, data) Done as `backend/metadata/essay-1.json` via `calibrate.py`, frozen after round 2.
- [x] 8. Experiment 5: final test run on the 17 writers; produce `backend/results/essay-1.json`; log numbers in `experiments.md`. (grader) Done 2026-12-01.
- [x] 9. Metadata tab and AI Settings tab. (frontend)
- [x] 10. Demo switch component and Calibrate tab with upload and step animation. (frontend, grader) Replays the frozen metadata.
- [x] 11. Start AI grading with fake ETA countdown, row-by-row progress, and summary, replaying the results file. (frontend) Replays the final test results.
- [x] 12. Live calibration mode: upload a zip (`scores.csv` + `essays/<id>.txt`), the backend grades it rubric-only and runs `calibrate.py`. Build an upload with `python backend/argrewrite.py export-upload --chunks 1 --out data/uploads/chunk1.zip`. Done 2026-12-01; about 3 minutes for 23 essays.
- [x] 13. Backend unit tests for every new endpoint, running with no key and no `data/` folder, alongside the existing five. (grader)
- [x] 14. Student feedback box under each rubric grade for both graders, live paths only (Compare graders, Regrade live). Separate call after scoring so the experiment prompt is unchanged. Done 2026-12-01.
- [x] 16. Short-answer assignment: Mohler loader and split, dataset adapter over both datasets, question-style rubric and reference views, reference-answer edits in the pipeline and grader, ladder script with a one-round design for short answers. (grader, data) 2026-12-02. Ten homeworks run on Kimi K3.1 Pro via Fireworks; results logged as experiment 8.
- [x] 15. Dry run with a network connection, scripted in headless Chrome on 2026-12-01: live calibration from the chunk-1 zip, Metadata tab, Start AI grading replay, catalog, Regrade live with feedback boxes, live Compare graders with the human column, quiz offline example. All passed. The no-network dry run was dropped by decision.

Items 1 to 6 and 13 do not need any model calls and can proceed in parallel with 7 and 8.

## Decisions made

- Human column shows the mean of the two raters, with both raters' values on hover. Metrics in `experiments.md` report against each rater and the mean.
- Start AI grading runs both graders for every student; the catalog shows both totals next to the human total.
- The quiz assignment was removed on 2026-12-01; the course has the essay assignment only.
- Student feedback is a demo feature on live paths only, not a metric.
- The test set is frozen. Any further tuning needs a new held-out set.
