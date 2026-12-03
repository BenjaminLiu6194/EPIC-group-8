# Running a fresh demo

Checklist for demo day. Environment setup is in `README.md`; this assumes it is done once already.

## Before the demo

1. **Reset the saved state.** The app keeps calibration metadata and AI results in `data/state/essay-1.json`, so restarting the servers does not reset the demo. Either press "Reset demo state" on the Start AI grading tab, or delete the file:

   ```sh
   rm -f data/state/essay-1.json
   ```

   Afterwards the course home shows the essay assignment as "Not started" and the Metadata tab shows its empty state.

2. **Check the pieces are in place.**
   - `backend/.env` has `ANTHROPIC_API_KEY` set. Without it, Compare graders and Regrade live show a key error; replay paths still work.
   - `data/argrewrite/` and `data/mohler/` are downloaded (see README "Datasets"); both splits are committed. Without the data, the assignment shows a setup message.
   - The short-answer replay files were produced on Fireworks (Kimi K3.1 Pro); the essay's on Anthropic (Claude Opus 5.5). Live paths use whichever provider `backend/.env` selects, so set `MODEL_PROVIDER` to match the assignment you want to demo live.
   - For live calibration, `data/uploads/chunk1.zip` exists. Build it with:

     ```sh
     python backend/argrewrite.py export-upload --chunks 1 --out data/uploads/chunk1.zip
     ```

3. **Start the servers**, two terminals from the repository root:

   ```sh
   conda activate coursealigned
   python backend/app.py
   ```

   ```sh
   npm run dev
   ```

   Open http://127.0.0.1:5173.

4. **Set the demo switch** (bottom right) before clicking anything. It remembers its last position in the browser.
   - **On**: Calibrate and Start AI grading replay committed files instantly. Calibrate loads the frozen metadata from the experiments; Start AI grading loads the real test-set results. Use this to show the actual numbers.
   - **Off**: Calibrate takes the zip upload and runs the real pipeline, about 3 minutes for 23 essays. Start AI grading grades all 17 students live, a minute or two.
   - Compare graders and Regrade live always call the model, whatever the switch says.

## Suggested order

1. Course home: two assignments, the essay and the short-answer homework, both "Not started".
2. Open the essay assignment. Rubric tab: ten criteria, four levels.
3. Grade tab: the catalog of 17 students with human totals and no AI scores yet.
4. Calibrate: with the switch off, drop in `chunk1.zip` and launch, or with the switch on, launch for the instant version. Either way the steps complete, the notes are saved, and a calibration report appears: signed error, absolute error, weighted kappa, and Spearman rho, each with a plain-language caption, next to the rater-vs-rater ceiling. In replay mode the report is before-versus-after on the held-out essays; in live mode it is the rubric-only diagnosis on the upload.
5. Metadata: the notes and anchor excerpts the aligned grader will now read.
6. Start AI grading: the roster fills in behind the ETA, then the summary shows what an instructor would see: how many graded, and the aligned grader's mean, lowest, and highest total. No human numbers here, since a real batch has none.
7. Click a student in the catalog: human, rubric-only, and aligned scores side by side. Press Regrade live to get the feedback boxes under each criterion.
8. Compare graders: pick a student so the human column appears, press Compare graders, and read the three columns.
9. The short-answer homework: Rubric shows the questions and reference answers; Calibrate (replay) loads notes and the rewritten reference answers; Reference solutions then shows each accepted answer next to the instructor's original; Start AI grading replays the held-out students. Its calibration report is per homework (5 or 6 students); the pooled result over all ten homeworks is in `experiments.md`: aligned error 0.49 out of 5 per answer, rubric-only 0.77, the two human graders 0.69 against each other (each AI scored against each grader individually and averaged, the same comparison the humans get).

## What the numbers mean

The replayed Start AI grading results are the experiment 5 test run: draft 1 of the 17 held-out writers, one pass, frozen metadata. The calibration report shown after Calibrate (and on the Metadata tab) pools all three drafts of those writers, 51 essays, scoring the AI against each rater individually and averaging: mean absolute error 3.56 for the aligned grader (95% CI 2.84 to 4.29) versus 5.01 rubric-only (4.08 to 5.90), with the two human raters at 4.06 against each other; signed error +0.32 (-1.34 to +1.91) versus +4.05 (+2.32 to +5.54). (Claude run; the Kimi rerun replaces these when it finishes.) Full tables are in `experiments.md`. Do not rerun the test set with different metadata; it is spent.

## Rules

- The essays are real student writing. Show them inside the app only. No screenshots of essay text in slides or shared documents, and never commit `data/`.
- Student names in the catalog are fictional and carry no information.
- If a live call fails on stage, the replay paths and the per-criterion explanations from the replayed results are enough to carry the demo.
