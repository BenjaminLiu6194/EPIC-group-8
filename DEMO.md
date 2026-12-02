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
   - `data/argrewrite/` is downloaded and `backend/split.json` exists (see README "Datasets"). Without the data, the essay assignment shows a setup message.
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

1. Course home: two assignments, the essay one "Not started".
2. Open the essay assignment. Rubric tab: ten criteria, four levels.
3. Grade tab: the catalog of 17 students with human totals and no AI scores yet.
4. Calibrate: with the switch off, drop in `chunk1.zip` and launch, or with the switch on, launch for the instant version. Either way the steps complete and the notes are saved.
5. Metadata: the notes and anchor excerpts the aligned grader will now read.
6. Start AI grading: the roster fills in behind the ETA, then the summary tiles show mean AI versus human totals and the error of each grader.
7. Click a student in the catalog: human, rubric-only, and aligned scores side by side. Press Regrade live to get the feedback boxes under each criterion.
8. Compare graders: pick a student so the human column appears, press Compare graders, and read the three columns.

## What the numbers mean

The replayed Start AI grading results are the experiment 5 test run: 17 held-out writers, one pass, frozen metadata. Mean absolute error 2.79 for the aligned grader versus 4.15 rubric-only, with the two human raters at 3.59 against each other. Full tables and intervals are in `experiments.md`. Do not rerun the test set with different metadata; it is spent.

## Rules

- The essays are real student writing. Show them inside the app only. No screenshots of essay text in slides or shared documents, and never commit `data/`.
- Student names in the catalog are fictional and carry no information.
- If a live call fails on stage, the replay paths and the per-criterion explanations from the replayed results are enough to carry the demo.
