# Experiments

Running log of what we have tested, what we found, and what is next. Add an entry for every run that produces a number, even a bad one. Keep raw outputs out of git; put them under `data/runs/` (ignored) and reference them by path here.

## Goal

Measure whether an AI grader informed by a course's past human grading agrees with human graders more closely than a rubric-only grader does. Primary metric is agreement with human scores on a held-out test set. Secondary metric is feedback quality.

## Setup

**Grader backbone.** Anthropic API through the Python SDK. Default model `claude-opus-5-5`, overridable with `ANTHROPIC_MODEL` in `backend/.env`. Structured JSON output, effort `medium`, adaptive thinking. Two graders share the prompt; the aligned grader additionally receives a list of grading metadata notes.

**Rubric descriptors.** ArgRewrite provides criterion names and scores but not the rubric text or the writing prompt. Both are reconstructed in `backend/course.json` from the templated sentences in the expert feedback, with unused levels written by hand; see README "Reconstructed rubric and prompt". Both graders see the same reconstruction. The baseline's leniency is therefore partly a property of the reconstructed descriptors, and the aligned-versus-baseline comparison is the result that holds regardless.

**Providers.** `backend/providers.py` puts every model call behind one function. `MODEL_PROVIDER=anthropic` (results logged before 2026-12-02) or `fireworks` (OpenAI-compatible endpoint). Since 2026-12-02 both datasets' headline results come from Kimi K3.1 Pro on Fireworks (experiments 8 and 10); the Claude essay results (experiments 5 and 6) are kept as the first run. Each run records the provider and model in its config.

**Experiment runner.** `backend/experiment.py` grades a chunk or the test set, resumes after failures, and computes every metric below in pure Python. `grade --chunk N --name X [--metadata file] [--both]`, then `metrics` and `disagreements` on `data/runs/X`.

**Grading metadata.** Produced by `backend/calibrate.py` from a graded run (see the 2026-12-01 log entries). Forms, per the charter:

1. Grading notes the model writes for itself about patterns in human grading.
2. Modified reference solutions that accept what human graders accepted.
3. Rubric edits that make implicit conventions explicit.

## Datasets

| Name | Location | Size | Scores | Feedback text | Status |
|---|---|---|---|---|---|
| Synthetic quiz fixtures | removed 2026-12-01 | 3 questions | hand-written | hand-written note per question | was the original demo; dropped once the essay assignment covered everything |
| ArgRewrite V.2 | `data/argrewrite/` (gitignored) | 86 writers x 3 drafts = 258 essays | 10 criteria, 1-4 scale, two raters (`c_` and `m_` columns in `meta-data/Scores/scores.xlsx`), total out of 40 | expert feedback on draft 1 only, 86 Word files | downloaded 2026-11-30, split generated 2026-12-01 |
| Mohler short answers | `data/mohler/` (gitignored) | 10 homeworks, 62 questions, 1,721 answers from 24-31 students each | 0-5 per answer, two graders (TA and author), reference answer per question | none | downloaded 2026-12-02, split generated (seed 17200), ladder run on all ten homeworks (experiment 8) |
| SEFORA | not downloaded | 564 college drafts, 5,684 inline instructor annotations | per rubric item | span-anchored inline + overall comments | candidate, CC BY-NC 4.0, github.com/ShayanPey/SEFORA |
| Exposía | not downloaded | 171 exposés, 767 reviews (2nd release) | 36 criteria | instructor justifications in 2nd cohort | candidate, access via TU Darmstadt repository unconfirmed |
| Hewlett short answer (ASAP-SAS) | not downloaded | 10 questions, 1000+ responses each | holistic, two raters | none | listed in charter, less subjective |
| Own quiz dataset | not collected | TBD | TBD | TBD | planned, survey-based |

ArgRewrite criteria: prompt, thesis, claim, evidence, reasoning, organization, rebuttal, precision, fluency, conventions. Essays are real student writing from a 2018 University of Pittsburgh study, CC BY 4.0. Cite Kashefi et al. 2022, Language Resources & Evaluation.

## Split

80/20 on ArgRewrite by writer, so all three drafts of one student land in the same bucket: 69 train writers, 17 test writers. The test set is not graded until the metadata is frozen.

The training set is further divided into three random chunks of about 23 writers for the round-based flow below. There is no separate validation set; each round's held-back chunk plays that role. Use a fixed seed and record it here once generated.

| Seed | Train writers | Chunk sizes | Test writers | Manifest path |
|---|---|---|---|---|
| 17200 | 69 | 23 / 23 / 23 | 17 | `backend/split.json` |

Test writers (ids): 3, 8, 9, 10, 20, 26, 29, 38, 44, 50, 58, 70, 71, 79, 84, 100, 101. Do not regenerate the split after any result is logged.

**Mohler short answers.** Per homework, 20% of students held out (5 or 6 per homework, 55 in all), the rest a single training set of 19 to 25. Seed 17200, `backend/split-mohler.json`. A submission is one student's whole homework; rubric items are the questions, 0 to 5 each. Metadata is per homework. The final metric pools every test answer across the ten homeworks at the item level (0 to 5), bootstrapping by submission.

First pass uses draft 1 only, since expert feedback exists only for draft 1 and a writer's three drafts are correlated. Drafts 2 and 3 are a later experiment.

## Alignment flow

Rounds of error analysis on the training chunks.

1. Grade chunk 1 with the rubric-only baseline. Compare to human scores per criterion.
2. Rank criteria by how often and in which direction the AI disagrees with the humans. A disagreement counts when the AI differs from the human by one or more points on the 1-4 scale. Ignore criteria where the AI-human gap is no larger than the gap between the two human raters. Since 2026-12-02 the pipeline also targets a criterion when the AI's mean signed error is 0.5 points or more in one direction, because on short answers the raters often disagree as much as the AI does while the AI is still systematically biased. The essay metadata was frozen before this change.
3. Write metadata targeting the top disagreements. Two forms, since ArgRewrite has a rubric but no reference answer:
   - **Notes per criterion.** For example "Evidence: graders awarded 3 when a claim had one relevant direct quotation even if the connection was not spelled out."
   - **Anchor examples.** A training essay excerpt at each score level for a criterion, with its human score.
4. Grade chunk 2 with the aligned grader. If agreement improved on the targeted criteria without regressing elsewhere, keep the metadata. Refine and repeat on chunk 3.
5. Freeze the metadata. Grade the test set once with both graders. That is the headline number.

Improvements between chunks are partly the notes fitting this prompt. That is expected for course-specific alignment, but only the test-set run is reported as the result.

## Metrics

- **Which human target.** Decided 2026-12-02 after review: every headline number scores the AI against each human rater individually and averages the two results. That is the same comparison the rater-vs-rater ceiling makes, so the two are comparable. Scoring against the raters' mean, as the log entries before this date did, flatters the AI because averaging two raters cancels part of each one's noise; those numbers are kept as a secondary "vs mean" line. The correction entry at the top of the log restates every headline table.
- **Quadratic weighted kappa.** Headline metric. Per criterion and on the total, AI versus each human rater (averaged), with versus-mean as secondary. Weighted so a two-point miss costs more than a one-point miss. Report next to the human-human kappa for the same criterion as the ceiling; the `Kappas` sheet in `scores.xlsx` has the authors' numbers.
- **Spearman rho.** Rank agreement on totals. Catches whether the AI orders essays the same way as humans. Blind to constant bias, so always pair with the signed error below. Coarse on single criteria because of ties on a 4-point scale.
- **Mean signed error and mean absolute error.** Per criterion. Signed error gives the direction of the gap, which decides what a note should say. Absolute error is the plain size of the gap.
- **Exact-match rate.** Per criterion. Easy to explain on demo day.
- **Confidence intervals.** Bootstrap over writers for every test-set number. With 17 test writers the intervals will be wide; do not read differences of a few hundredths as real.
- **Feedback quality.** Not measured, by decision on 2026-12-01. Both graders write student-facing feedback per rubric item plus an overall comment in a second call after scoring, on the live demo paths only (Compare graders, Regrade live). The scoring prompt used in the experiments is unchanged. Feedback is for the demo, not a metric.
- **Metadata usage.** How often the aligned grader reports applying each note, and whether applied notes correlate with moving the score toward the human.

## Log

Newest first. One entry per run. Include the commit hash, model, dataset and split, what changed from the previous run, the numbers, and what you concluded.

### 2026-12-02 Experiment 10: the essay ladder rerun end to end on Kimi K3.1 Pro (essay headline)

- Commit: see the results commit. Runs: `data/runs/essay-1-baseline-chunk1`, `essay-1-round1-chunk2`, `essay-1-round2-chunk3`, `essay-1-final-test`, `-d2`, `-d3`. Metadata `backend/metadata/essay-1.json` (round-1 snapshot alongside); the Claude artifacts are kept as `essay-1-claude*.json`. Model `fireworks:kimi-k3p1-pro` for grading and note writing. 26 minutes for the ladder, no failed calls.
- Why: so that both datasets' headline numbers come from one model and one procedure. Same split, same three chunks, same test writers as the Claude run. Order of events, for the record: the test set had been graded by Kimi once before with Claude's notes (experiment 9); that run wrote no notes and changed no settings, and this ladder used the design and targeting rule fixed before it. Kimi's notes here were written from the training chunks only.
- Ladder, fair comparison (AI vs each rater averaged), totals out of 40:

  | Step | Grader | Signed | MAE | QWK | Rater vs rater MAE / QWK |
  |---|---|---|---|---|---|
  | chunk 1 baseline | rubric only | +7.96 | 7.96 | 0.20 | 3.30 / 0.60 |
  | chunk 2, round-1 notes | rubric only | +8.54 | 8.54 | 0.28 | 3.87 / 0.64 |
  | chunk 2, round-1 notes | aligned | +2.76 | 3.85 | 0.58 | |
  | chunk 3, round-2 notes | rubric only | +8.65 | 8.65 | 0.10 | 3.30 / 0.55 |
  | chunk 3, round-2 notes | aligned | +3.09 | 4.00 | 0.36 | |

  Round 1 targeted rebuttal, reasoning, organization, fluency; round 2 added claims, conventions, prompt, thesis. 9 notes, 15 anchors, no reference edits (the essay has no reference answer).
- Test, draft 1, 17 writers: rubric only +6.97 / MAE 7.09 / QWK 0.13; aligned +1.85 / 3.32 (2.44 to 4.32) / 0.55 (0.25 to 0.73); rater vs rater 3.59 / 0.54.
- Test, pooled over all 51 held-out essays (drafts 1 to 3), bootstrap by writer:

  | Grader | Signed (95% CI) | MAE vs each rater (95% CI) | QWK vs each rater (95% CI) | Spearman vs each (95% CI) |
  |---|---|---|---|---|
  | Rubric only | +7.66 (+5.73 to +9.72) | 7.95 (6.20 to 9.84) | 0.12 (0.02 to 0.22) | 0.33 (-0.02 to 0.58) |
  | Aligned | +2.34 (+0.60 to +4.03) | 4.32 (3.48 to 5.23) | 0.42 (0.20 to 0.58) | 0.49 (0.17 to 0.70) |
  | Human vs human | n/a* | 4.06 | 0.46 | 0.53 |

  Secondary, vs mean: rubric only 7.68 / 0.12 / 0.40, aligned 3.74 / 0.48 / 0.61.
- Conclusions:
  1. Kimi's rubric-only essay grader is very lenient, +7.7 points out of 40, and near chance on kappa. Kimi's own notes cut the bias by two thirds and the error by almost half, with no interval overlap, and bring kappa to the human-human level (0.42 vs 0.46) and error to just above it (4.32 vs 4.06, intervals overlapping).
  2. Compared with experiment 9, Kimi-written notes beat Claude-written notes for Kimi on every metric (MAE 4.32 vs 5.50, QWK 0.42 vs 0.26). Metadata works best when the model that will grade is the one that wrote it, which is how the tool is meant to be used.
  3. Compared with Claude's own run (experiments 5 and 6, fair numbers: aligned MAE 3.56, QWK 0.42), Kimi lands at the same kappa and a somewhat higher error, from a much worse starting point (+7.7 vs +4.1). The alignment effect is larger on Kimi because there was more to fix.
  4. A residual +2.3 bias remains on the pooled drafts, mostly from drafts 2 and 3 where the notes, written from draft-1 chunks, do not fully carry over; on draft 1 alone the bias is +1.85 and the error is below the human-human gap.
  5. Headline for the essay from here: this entry. Claude's entries stay as the record of the first run.
- \* Signed error has no meaning between two raters.

### 2026-12-02 Correction: headline numbers restated against each rater individually

- Why: the entries below scored the AI against the mean of the two raters while comparing that to the two raters against each other. Averaging two raters cancels part of each one's noise, so the AI had an easier target than either human did. The visible symptom was the short-answer rubric-only grader "beating" the humans on error. From now on every headline scores the AI against rater C and against rater M separately and averages the two; the vs-mean numbers are kept as a secondary line. `experiment.py`, the pooled command, the replay summaries, and the in-app calibration report all use the fair comparison as of this entry. Bias (signed error) is identical under both targets.
- **Short answers, Kimi K3.1 Pro (experiment 8), 340 held-out answers, 0 to 5, bootstrap by student:**

  | Grader | Signed (95% CI) | MAE vs each rater (95% CI) | QWK vs each rater (95% CI) | Spearman vs each (95% CI) |
  |---|---|---|---|---|
  | Rubric only | -0.53 (-0.63 to -0.43) | 0.77 (0.66 to 0.87) | 0.63 (0.57 to 0.68) | 0.72 (0.66 to 0.78) |
  | Aligned | -0.06 (-0.13 to +0.01) | 0.49 (0.40 to 0.57) | 0.71 (0.65 to 0.76) | 0.75 (0.70 to 0.80) |
  | Grader C vs grader M | n/a* | 0.69 | 0.52 | 0.63 |

  Secondary, vs mean: rubric only 0.73 / 0.68 / 0.81, aligned 0.41 / 0.80 / 0.83 (MAE / QWK / Spearman). Against the two raters separately: the AI agrees far better with grader M (aligned MAE 0.42, QWK 0.84) than with the TA, grader C (0.55, 0.58); the TA is the lenient grader. Reading: the rubric-only grader is now slightly worse than a second human on error, not better, which removes the suspicious result. The aligned grader is still better than a second human on every metric with non-overlapping intervals against rubric-only.
- **Essay, Claude Opus 5.5 (experiments 5 and 6), 51 held-out essays, out of 40, bootstrap by writer:**

  | Grader | Signed (95% CI) | MAE vs each rater (95% CI) | QWK vs each rater (95% CI) | Spearman vs each (95% CI) |
  |---|---|---|---|---|
  | Rubric only | +4.05 (+2.32 to +5.54) | 5.01 (4.08 to 5.90) | 0.31 (0.15 to 0.44) | 0.52 (0.22 to 0.69) |
  | Aligned | +0.32 (-1.34 to +1.91) | 3.56 (2.84 to 4.29) | 0.42 (0.18 to 0.61) | 0.49 (0.15 to 0.68) |
  | Human vs human | n/a* | 4.06 | 0.46 | 0.53 |

  Secondary, vs mean: rubric only 4.72 / 0.36 / 0.64, aligned 3.07 / 0.52 / 0.57. Reading: the aligned grader's error is still below the human-human gap, but its kappa is now at the human-human level rather than above it. The bias removal and the error reduction stand; "agrees more closely than the raters agree with each other" is true for error and not for kappa.
- **Essay, Kimi with the Claude-written notes (experiment 9):** rubric only MAE 7.66, QWK 0.16; aligned MAE 5.50, QWK 0.26; human-human 4.06 / 0.46. Same conclusion as before, partial transfer.
- \* Signed error has no meaning between two raters.

### 2026-12-02 Experiment 9: essay test set graded by Kimi K3.1 Pro with the frozen Claude-written metadata

- Commit: uncommitted at time of writing. Runs: `data/runs/final-test-kimi-d1`, `-d2`, `-d3`. Model `fireworks:kimi-k3p1-pro` via `backend/providers.py`, reasoning low. The metadata is the frozen essay file, written by Claude in experiments 3 and 4 and not changed.
- Question: does the metadata transfer to a different model, and does a different model have the same baseline bias?
- Numbers, pooled over all 51 test essays (17 writers, drafts 1 to 3), bootstrap by writer:

  | Grader | Signed (95% CI) | MAE (95% CI) | QWK (95% CI) | Spearman (95% CI) |
  |---|---|---|---|---|
  | Rubric only, Kimi | +7.48 (+5.64 to +9.21) | 7.50 (5.66 to 9.21) | 0.17 (0.04 to 0.30) | 0.56 (0.22 to 0.76) |
  | Aligned, Kimi | +4.52 (+2.65 to +6.69) | 5.17 (3.67 to 6.92) | 0.28 (0.00 to 0.53) | 0.41 (-0.05 to 0.73) |
  | Rubric only, Claude (experiment 6) | +4.05 | 4.72 | 0.36 | 0.64 |
  | Aligned, Claude (experiment 6) | +0.32 | 3.07 | 0.52 | 0.57 |
  | Human vs human | n/a* | 4.06 | 0.46 | 0.53 |

  \* Signed error has no meaning between two raters.

- Conclusions:
  1. Kimi's rubric-only grader is far more lenient on these essays than Claude's: +7.5 points out of 40 against +4.1, and its kappa is near chance. The same reconstructed rubric produces different baseline behavior on different models.
  2. The frozen notes help Kimi, cutting the bias by 3 points and the error by 2.3 with non-overlapping intervals, but they do not bring it to the human-human level the way they did for Claude. Metadata transfers across models partially: it carries course conventions, but it was written against Claude's particular miscalibration and only partly matches Kimi's.
  3. The natural fix is to let the pipeline write Kimi's own notes from Kimi's own baseline, which is what the short-answer experiment does. A Kimi-written essay round would need a fresh held-out set, since the test set is spent for this metadata.
  4. A first attempt at drafts 2 and 3 silently regraded draft 1 because of a draft-precedence bug introduced with the dataset adapter; it was caught by the human-human error coming out identical to the draft-1 value, fixed with a regression test, and the drafts rerun. The Claude draft runs predate the bug.

### 2026-12-02 Experiment 8: short-answer ladder on the ten Mohler homeworks (headline for this dataset)

- Commit: `5e8099f` holds the metadata and replay files. Runs: `data/runs/saq-<k>-train-baseline`, `saq-<k>-final-test`. Model `fireworks:kimi-k3p1-pro` for every call, grading and note writing alike, via `backend/providers.py` (reasoning low for grading, high for notes).
- Design: one training set per homework (19 to 25 students), rubric-only baseline on it, one pipeline pass per homework writing notes, anchors, and reference-answer edits for the questions the targeting rule picked, freeze, then one test run on the 5 or 6 held-out students with both graders. The ladder script ran all ten unattended in about 45 minutes; one grade in homework 2's training baseline failed and was left out of that homework's note evidence. Every test run is complete.
- Metadata written: 51 notes, 45 anchors, 40 reference-answer edits across 62 questions, 41 questions targeted. On the test submissions the aligned grader reported applying reference edits 220 times and notes 177 times, so the rewritten references are the form doing most of the work.
- Numbers, item level: every test answer on its 0 to 5 scale, 340 answers from 55 students, bootstrap resampling students:

  | Grader | Signed (95% CI) | MAE (95% CI) | QWK (95% CI) | Spearman (95% CI) | Exact | Within 1 |
  |---|---|---|---|---|---|---|
  | Rubric only | -0.53 (-0.63 to -0.43) | 0.73 (0.63 to 0.82) | 0.68 (0.62 to 0.73) | 0.81 (0.75 to 0.86) | 47% | 74% |
  | Aligned | -0.06 (-0.13 to +0.01) | 0.41 (0.33 to 0.49) | 0.80 (0.74 to 0.84) | 0.83 (0.78 to 0.87) | 56% | 91% |
  | Grader vs grader | n/a* | 0.69 | 0.52 | 0.63 | 60% | |

  \* Signed error has no meaning between two graders.

  Per homework, totals (out of 20 to 35), 5 or 6 test students each; noisy, shown for completeness:

  | Homework | Rubric only signed / MAE | Aligned signed / MAE | Grader-vs-grader MAE |
  |---|---|---|---|
  | 1 | -4.50 / 4.67 | -1.50 / 1.67 | 3.33 |
  | 2 | -4.83 / 4.83 | +0.00 / 1.17 | 4.67 |
  | 3 | -2.75 / 2.75 | +0.58 / 1.75 | 3.50 |
  | 4 | -3.42 / 3.42 | -0.92 / 1.25 | 3.17 |
  | 5 | -1.25 / 1.75 | -0.25 / 0.92 | 0.83 |
  | 6 | -2.60 / 3.00 | +0.60 / 1.60 | 3.20 |
  | 7 | -4.10 / 4.10 | +0.30 / 1.70 | 3.00 |
  | 8 | -1.90 / 1.90 | -0.90 / 1.30 | 4.60 |
  | 9 | -2.70 / 2.70 | -0.10 / 0.70 | 2.20 |
  | 10 | -4.50 / 4.50 | -1.50 / 1.70 | 7.40 |

- Conclusions:
  1. Headline: on held-out answers the aligned grader's error against the two graders is 0.41 points out of 5, versus 0.73 rubric-only and 0.69 between the two human graders themselves. Its bias is zero within the interval; the rubric-only grader is half a point too strict. Kappa 0.80 against 0.68, well above the grader-vs-grader 0.52. No interval overlaps between the two AI graders on any metric except Spearman.
  2. The direction of the baseline error is the opposite of the essay's. On short answers the rubric-only grader docks correct answers that do not echo the reference wording: it gave 33 zeros where the humans gave only 12. The aligned grader gave 13. Rewriting the reference into what the graders accepted is exactly the right fix for this failure, which is why the reference edits dominate the applied metadata.
  3. The aligned grader is closer to the two human graders than they are to each other on every pooled metric, on this dataset where the two graders disagree a lot (exact agreement 60%).
  4. The effect holds in every one of the ten homeworks individually, despite 5 or 6 students each. Ordering (Spearman) barely moves, as with the essay: alignment fixes calibration, not ranking.
  5. Caveats: one model (Kimi K3.1 Pro) wrote the notes and did the grading; one course; the reference edits were written from 19 to 25 students' answers per question and could be overfitted to this class's answer patterns, though the test students are disjoint. A Claude run of the same ladder would show whether the size of the effect is model-specific.
- Not done: the same ladder on Claude; feedback quality.

### 2026-12-01 Demo check: live calibration from an upload (not an experiment)

- The Calibrate tab's live mode was exercised end to end with `data/uploads/chunk1.zip` (chunk 1, 23 essays, two-rater scores). The backend graded the upload rubric-only and ran `calibrate.py` on it: 3 minutes 16 seconds, 5 notes, 6 anchors, no dropped anchors. Targets came out as conventions, prompt, fluency, rebuttal, the same four as experiment 2 in a different order, since the baseline grades are a fresh sample. Run folder `data/runs/upload-essay-1-20261201-194337/`. Not logged as a result; the state was reset afterwards.

### 2026-12-01 Experiment 6: drafts 2 and 3 of the test writers

- Commit: uncommitted at time of writing. Runs: `data/runs/final-test-d2/`, `data/runs/final-test-d3/`. Pooled with `python backend/experiment.py pooled data/runs/final-test data/runs/final-test-d2 data/runs/final-test-d3`.
- Setup: same 17 test writers, their draft 2 and draft 3 essays, both graders, the same frozen metadata. The metadata was derived from draft 1 only, so this also tests whether draft-1 conventions transfer to revisions. Each draft treated as an independent essay (no draft-1 feedback as context). 68 calls, no errors. Draft 3 essay files lack the `draft3_` prefix; loader fixed.
- Numbers per draft, totals out of 40 (n=17 each):

  | Draft | Grader | Signed | MAE | QWK | Spearman | Human-human MAE / QWK / rho |
  |---|---|---|---|---|---|---|
  | 1 | rubric only | +3.38 | 4.15 | 0.41 | 0.67 | 3.59 / 0.54 / 0.63 |
  | 1 | aligned | -0.09 | 2.79 | 0.52 | 0.54 | |
  | 2 | rubric only | +3.85 | 4.44 | 0.35 | 0.69 | 4.29 / 0.45 / 0.47 |
  | 2 | aligned | +0.50 | 3.15 | 0.53 | 0.59 | |
  | 3 | rubric only | +4.91 | 5.56 | 0.30 | 0.62 | 4.29 / 0.39 / 0.52 |
  | 3 | aligned | +0.56 | 3.26 | 0.47 | 0.59 | |

  Pooled over all 51 test essays, bootstrap resampling writers so that a writer's three drafts stay together:

  | Grader | Signed (95% CI) | MAE (95% CI) | QWK (95% CI) | Spearman (95% CI) |
  |---|---|---|---|---|
  | Rubric only | +4.05 (+2.32 to +5.54) | 4.72 (3.61 to 5.75) | 0.36 (0.17 to 0.50) | 0.64 (0.32 to 0.82) |
  | Aligned | +0.32 (-1.34 to +1.91) | 3.07 (2.27 to 3.86) | 0.52 (0.23 to 0.70) | 0.57 (0.19 to 0.76) |
  | Human vs human | n/a* | 4.06 | 0.46 | 0.53 |

  \* Signed error has no meaning between two raters: rater C minus rater M is just the negative of M minus C, and neither is the reference. The other three metrics are symmetric, so they serve as the ceiling.

- Conclusions:
  1. The draft-1 metadata transfers to revisions. On every draft the aligned grader has lower error, no leniency, and higher kappa than the rubric-only grader, and on every draft its kappa is at or above the human-human kappa.
  2. Pooling triples the essay count and the MAE intervals now separate cleanly (3.61 to 5.75 versus 2.27 to 3.86). The signed-error interval for the aligned grader straddles zero; for the rubric-only grader it does not. Those two are the defensible headline claims.
  3. Spearman stays unresolved. Pooled rho is 0.64 rubric-only versus 0.57 aligned with heavily overlapping intervals, and both are around the human-human 0.53. The alignment fixes calibration, not ordering, and the data cannot show a change in ordering either way.
  4. The raters agree less with each other on later drafts (QWK 0.54, 0.45, 0.39), and the rubric-only grader gets more lenient on later drafts (+3.4, +3.9, +4.9). Revised essays read better on the surface, which the baseline rewards and the raters did not.
  5. Intervals are still wide because 17 writers is the real sample size; pooling drafts adds essays but not independent writers.
- Not done: feedback quality. Draft-1 expert feedback as context for grading drafts 2 and 3 is still an open question.

### 2026-12-01 Experiment 5: final test run (headline result)

- Commit: uncommitted at time of writing. Run: `data/runs/final-test/`. Demo replay file: `backend/results/essay-1.json` (committed, built from this run).
- Setup: the 17 held-out test writers, draft 1, graded once with both graders. Aligned grader used the frozen round-2 metadata (`backend/metadata/essay-1.json`, 6 notes, 9 anchors). Same model and settings as every run above. No errors, 34 calls.
- Numbers, totals out of 40 (n=17, bootstrap 95% intervals over writers):

  | Grader | Signed | MAE | QWK vs mean | Spearman |
  |---|---|---|---|---|
  | Rubric only | +3.38 | 4.15 (3.15 to 5.12) | 0.41 (0.15 to 0.59) | 0.67 (0.28 to 0.87) |
  | Aligned, frozen round 2 | -0.09 | 2.79 (1.88 to 3.76) | 0.52 (0.20 to 0.70) | 0.54 (0.08 to 0.82) |
  | Human vs human | n/a* | 3.59 | 0.54 | 0.63 |

  \* Signed error has no meaning between two raters: rater C minus rater M is just the negative of M minus C, and neither is the reference. The other three metrics are symmetric, so they serve as the ceiling.

  Per criterion, signed error and MAE versus the rater mean, and exact-match rate averaged over the two raters:

  | Criterion | Human-human MAE | Rubric only | Aligned | Exact: rubric / aligned / human-human |
  |---|---|---|---|---|
  | prompt | 0.47 | -0.18 / 0.65 | 0.00 / 0.65 | 35% / 35% / 53% |
  | thesis | 0.59 | +0.18 / 0.59 | +0.06 / 0.53 | 38% / 44% / 47% |
  | claims | 0.59 | +0.18 / 0.47 | -0.12 / 0.41 | 56% / 53% / 47% |
  | evidence | 0.65 | -0.09 / 0.38 | -0.38 / 0.56 | 62% / 53% / 53% |
  | reasoning | 0.59 | +0.29 / 0.41 | -0.06 / 0.53 | 47% / 38% / 53% |
  | organization | 0.76 | +0.21 / 0.56 | +0.03 / 0.50 | 38% / 44% / 41% |
  | rebuttal | 1.24 | +0.68 / 0.91 | -0.44 / 0.91 | 26% / 26% / 18% |
  | precision | 0.71 | +0.71 / 0.71 | +0.29 / 0.47 | 32% / 50% / 41% |
  | fluency | 0.53 | +0.68 / 0.68 | +0.26 / 0.44 | 35% / 47% / 59% |
  | conventions | 0.65 | +0.74 / 0.74 | +0.26 / 0.44 | 35% / 59% / 35% |

- Conclusions:
  1. Headline: on held-out essays, the aligned grader's mean absolute error against the human raters is 2.79 points out of 40 versus 4.15 for the rubric-only grader, and below the 3.59 the two human raters show against each other. Its leniency is gone (-0.09 versus +3.38). QWK rose from 0.41 to 0.52, essentially at the human-human 0.54.
  2. The effect is smaller than on the training chunks (where MAE halved) and the MAE intervals overlap slightly (3.15 to 5.12 versus 1.88 to 3.76). With 17 essays this is the expected precision; report the intervals, not just the point estimates.
  3. The gain is almost entirely bias removal. Rank agreement did not improve: Spearman fell from 0.67 to 0.54, inside a very wide interval. The notes teach the grader how strict the course is, not how to order essays better.
  4. Where it helped: the four targeted criteria. Fluency, conventions, and precision each lost about a third of their error and exact match on conventions rose from 35% to 59%, above the raters' own 35%. Rebuttal's bias flipped sign (+0.68 to -0.44) with the same MAE, which is the round-2 overshoot noted on chunk 3.
  5. Where it hurt: evidence (MAE 0.38 to 0.56, now too strict at -0.38) and reasoning (0.41 to 0.53). Neither had a note of its own in round 1; reasoning got one in round 2 and evidence got only the global norms note. The strictness note appears to push criteria that were already calibrated below the humans. A future round should scope the norms note to the criteria it was derived from, or add "do not lower" guidance for calibrated criteria.
  6. The test baseline was less lenient than the training chunks (+3.4 versus +5.2), so the test writers happened to be a slightly easier draw for the rubric-only grader.
- Not done: feedback quality was not measured; only scores. Drafts 2 and 3 untouched.

### 2026-12-01 Round 2: notes revised on chunk 2, checked on chunk 3

- Commit: uncommitted at time of writing. Runs: `data/runs/round2-chunk3/`. Metadata: `backend/metadata/essay-1.json` (round 2); the round-1 file is kept as `backend/metadata/essay-1-round1.json`.
- Setup: `calibrate.py revise` on the chunk 2 aligned run. It targeted the criteria where the aligned grader's error still exceeded the human-human error: prompt (+0.22), reasoning (+0.02), conventions (0.00). Rebuttal's undershoot was left alone because its error was already far below the human-human gap. Three model calls; 6 notes and 9 anchors after revision. Then both graders on chunk 3 (23 unseen writers). Pipeline arm only, per decision to drop the hand-written arm.
- Numbers, chunk 3 totals out of 40 (n=23). Chunk 3 is a harder chunk: the raters agree less with each other here (human-human QWK 0.55, MAE 3.30, prompt human-human QWK 0.15).

  | Grader | Signed | MAE (95% CI) | QWK vs mean (95% CI) | Spearman |
  |---|---|---|---|---|
  | Rubric only | +5.17 | 5.30 (4.11 to 6.46) | 0.19 (0.03 to 0.33) | 0.41 |
  | Aligned, round 2 | +0.87 | 2.52 (1.83 to 3.35) | 0.53 (0.15 to 0.73) | 0.50 |
  | Human vs human | n/a* | 3.30 | 0.55 | 0.60 |

  \* Signed error has no meaning between two raters: rater C minus rater M is just the negative of M minus C, and neither is the reference. The other three metrics are symmetric, so they serve as the ceiling.

  Per criterion, signed error and MAE versus the rater mean:

  | Criterion | Human-human MAE | Rubric only | Aligned |
  |---|---|---|---|
  | prompt | 0.57 | -0.11 / 0.46 | -0.11 / 0.54 |
  | thesis | 0.43 | +0.48 / 0.57 | +0.30 / 0.48 |
  | claims | 0.52 | +0.13 / 0.52 | -0.17 / 0.43 |
  | evidence | 0.57 | +0.33 / 0.46 | +0.20 / 0.46 |
  | reasoning | 0.70 | +0.57 / 0.74 | +0.26 / 0.61 |
  | organization | 0.83 | +0.15 / 0.50 | -0.07 / 0.54 |
  | rebuttal | 0.78 | +1.13 / 1.17 | -0.26 / 0.70 |
  | precision | 0.61 | +0.74 / 0.83 | +0.35 / 0.65 |
  | fluency | 0.65 | +0.80 / 0.80 | +0.11 / 0.54 |
  | conventions | 0.52 | +0.96 / 0.96 | +0.26 / 0.39 |

- Conclusions:
  1. The round-1 result replicates on a third, harder chunk: leniency +5.2 to +0.9, MAE halved, MAE and QWK intervals of the two graders do not overlap. The aligned grader's MAE (2.52) is below the human-human MAE (3.30) and its QWK (0.53) matches the human-human QWK (0.55).
  2. Per criterion the aligned grader is better or equal on 8 of 10 by MAE. Prompt (+0.08) and organization (+0.04) are slightly worse, both well inside noise, and on prompt the humans themselves barely agree on this chunk.
  3. The rebuttal undershoot persists (-0.26) and precision and conventions are still a little lenient. These are candidates for a round 3, but with 23-essay chunks the expected gains are at the noise floor, and every further round makes the training chunks less independent.
  4. Decision: freeze the round-2 metadata. Next and last run is experiment 5 on the 17 test writers, once, with both graders.
- Next: experiment 5 (done, see above).

### 2026-12-01 Experiments 3 and 4: round-1 metadata checked on chunk 2

- Commit: uncommitted at time of writing. Scripts: `backend/calibrate.py` (pipeline), `backend/experiment.py`. Runs: `data/runs/round1-chunk2/` (rubric-only and pipeline-aligned), `data/runs/round1-chunk2-hand/` (hand-written-aligned).
- Setup: metadata written from the chunk 1 baseline only, then checked on chunk 2 (23 unseen writers, draft 1), same model and settings as experiment 2. Two metadata arms:
  - **Pipeline** (`backend/metadata/essay-1.json`): `calibrate.py generate` picked the four criteria whose AI error exceeded the human-human error (fluency, conventions, rebuttal, prompt), wrote a course-norms note in code, and made one model call per criterion with every essay's AI score, explanation, and both rater scores plus full text of the five largest gaps. Produced 5 notes and 6 anchor quotes, all located verbatim in agreed-score essays. 4 model calls.
  - **Hand** (`backend/metadata/essay-1-hand.json`): the same four criteria, notes written by a person from the same table. 5 notes, 4 anchors.
- Numbers, chunk 2 totals out of 40 (n=23, human-human on this chunk: MAE 3.87, QWK 0.64, Spearman 0.69):

  | Grader | Signed | MAE (95% CI) | QWK vs mean (95% CI) | Spearman |
  |---|---|---|---|---|
  | Rubric only | +4.59 | 4.63 (3.43 to 5.80) | 0.48 (0.31 to 0.63) | 0.78 |
  | Aligned, pipeline notes | +0.80 | 2.41 (1.74 to 3.15) | 0.75 (0.54 to 0.87) | 0.81 |
  | Aligned, hand notes | +0.50 | 2.54 (1.93 to 3.20) | 0.73 (0.60 to 0.82) | 0.82 |

  Per criterion, signed error and MAE versus the rater mean:

  | Criterion | Human-human MAE | Rubric only | Pipeline | Hand |
  |---|---|---|---|---|
  | fluency (target) | 0.57 | +0.76 / 0.80 | +0.20 / 0.46 | -0.37 / 0.50 |
  | conventions (target) | 0.43 | +0.78 / 0.78 | -0.09 / 0.43 | -0.17 / 0.39 |
  | rebuttal (target) | 0.91 | +0.80 / 0.89 | -0.37 / 0.37 | +0.15 / 0.59 |
  | prompt (target) | 0.35 | -0.35 / 0.57 | +0.48 / 0.57 | +0.22 / 0.52 |
  | thesis | 0.57 | +0.59 / 0.63 | +0.37 / 0.46 | +0.33 / 0.41 |
  | claims | 0.48 | +0.46 / 0.54 | +0.11 / 0.41 | +0.07 / 0.46 |
  | evidence | 0.57 | +0.20 / 0.50 | -0.02 / 0.46 | +0.07 / 0.54 |
  | reasoning | 0.48 | +0.50 / 0.67 | +0.11 / 0.50 | +0.11 / 0.54 |
  | organization | 0.65 | +0.20 / 0.50 | -0.15 / 0.46 | -0.11 / 0.63 |
  | precision | 0.78 | +0.65 / 0.70 | +0.17 / 0.35 | +0.22 / 0.35 |

- Metadata usage: both graders reported applying every note on every essay (23 of 23), so `usedMetadata` on notes carries no signal. Anchors were applied selectively (5 to 15 essays each), which is informative.
- Conclusions:
  1. The mechanism works, and on unseen essays. The constant leniency of +4.6 points fell to under +1, MAE halved, and kappa went from 0.48 to 0.75, above the human-human 0.64 on this chunk. The confidence intervals of the rubric-only and aligned graders do not overlap on MAE.
  2. The pipeline's notes were as good as or better than the hand-written ones on 7 of 10 criteria and had no regressions; the hand arm regressed on organization. Experiment 4 therefore supersedes experiment 3: use the pipeline from here on, keep the hand file only as a record.
  3. The course-norms note generalizes: criteria that had no note of their own (thesis, claims, reasoning, precision) also moved toward the humans, which says most of the baseline error was a global leniency rather than ten separate conventions.
  4. Two overshoots to fix in round 2: rebuttal is now scored below the humans (-0.37) and prompt flipped from too strict to too lenient (+0.48, MAE unchanged). The prompt note's "routinely received 4" is too strong.
  5. Caveats: n=23, wide intervals, and chunk 2 will now be used to revise the notes, so it is no longer a clean check. Chunk 3 is the next clean check, and the test set has still not been touched.
- Next: `calibrate.py revise` on `round1-chunk2`, then `--both` on chunk 3. If chunk 3 holds, freeze and run experiment 5 on the test set.

### 2026-12-01 Experiment 2: rubric-only baseline on chunk 1

- Commit: uncommitted at time of writing. Script: `backend/experiment.py`. Raw outputs: `data/runs/baseline-chunk1/` (gitignored).
- Setup: `claude-opus-5-5`, effort medium, structured output, no metadata. Chunk 1 of the training split (23 writers), draft 1. One call per essay, 11 to 25 seconds each, 4 in parallel. One transient API failure on writer 74, fixed by rerunning (the script now resumes and only retries errors).
- Change from previous: first model run.
- Numbers, totals out of 40 (n=23):

  | | AI vs mean of raters | AI vs rater C | AI vs rater M | rater C vs rater M (ceiling) |
  |---|---|---|---|---|
  | Mean score | 28.3 vs 23.1 (signed +5.2) | | | |
  | Mean absolute error | 5.35 (95% CI 4.15 to 6.43) | | | 3.30 |
  | Quadratic weighted kappa | 0.30 (95% CI 0.08 to 0.51) | 0.22 | 0.35 | 0.60 |
  | Spearman rho | 0.53 (95% CI 0.06 to 0.82) | 0.43 | 0.58 | 0.51 |

  Per criterion, AI minus human mean, and the excess of the AI's absolute error over the human-human absolute error (positive means the AI disagrees with the humans more than they disagree with each other):

  | Criterion | AI mean | Human mean | Signed | Excess MAE | QWK vs C / M / human-human |
  |---|---|---|---|---|---|
  | fluency | 3.22 | 2.37 | +0.85 | +0.41 | 0.12 / 0.02 / 0.63 |
  | conventions | 3.26 | 2.48 | +0.78 | +0.35 | 0.29 / 0.20 / 0.55 |
  | rebuttal | 2.96 | 1.83 | +1.13 | +0.26 | 0.05 / 0.14 / 0.36 |
  | prompt | 2.78 | 3.15 | -0.37 | +0.20 | -0.02 / 0.24 / 0.56 |
  | organization | 2.70 | 2.35 | +0.35 | +0.04 | 0.41 / 0.67 / 0.59 |
  | thesis | 2.87 | 2.50 | +0.37 | +0.02 | 0.47 / 0.58 / 0.66 |
  | reasoning | 2.70 | 1.87 | +0.83 | 0.00 | 0.03 / 0.08 / 0.11 |
  | claims | 2.78 | 2.33 | +0.46 | -0.11 | 0.34 / 0.48 / 0.42 |
  | precision | 3.04 | 2.46 | +0.59 | -0.11 | -0.01 / 0.03 / 0.26 |
  | evidence | 2.00 | 1.76 | +0.24 | -0.28 | 0.29 / 0.32 / 0.15 |

- Conclusions:
  1. The baseline is lenient. It scores 5 points high out of 40 on average and above the humans on 9 of 10 criteria. Rank order is reasonable (Spearman 0.53, in line with the human-human 0.51) but the kappa (0.30) is half the human-human ceiling (0.60) mainly because of the constant upward shift. A note that simply says "this course's raters score low" is the obvious first intervention, but see 3.
  2. The targets for round 1 metadata, in order: fluency, conventions, rebuttal, prompt. On fluency and conventions the humans agree with each other well (kappa 0.63, 0.55) and the AI does not, so there is a convention to learn. The explanations show the pattern: the AI calls an essay with several awkward sentences "Level 3, most sentences clear" where both raters gave 1; it gives conventions 4 with "few errors" where raters gave 2 and 3. On rebuttal the AI awards 3 for a paragraph that states the opposing view with reasons, where both raters gave 1 if it was not refuted. On prompt the AI goes the other way and penalizes missing reading-based evidence, which the raters score under evidence instead.
  3. Reasoning, precision, and evidence are already at or below the human-human disagreement, and the humans themselves barely agree on reasoning (kappa 0.11) and evidence (0.15). Notes there are unlikely to be measurable with 23 essays. Leave them alone in round 1.
  4. Thesis, claims, and organization are the AI's best criteria and need no note.
- Next: experiment 3. Write notes for fluency, conventions, rebuttal, and prompt from the explanations in `data/runs/baseline-chunk1/`, run `--both` on chunk 2, and check that the four targeted criteria move without the others regressing.

### 2026-12-01 Loader, split, and course-shaped backend

- Commit: uncommitted at time of writing.
- Change: `backend/argrewrite.py` loads essays, two-rater scores, and expert feedback; `split --seed 17200` wrote `backend/split.json` and the roster. `backend/course.json` defines the essay assignment with a reconstructed prompt and four-level descriptors per criterion. `backend/app.py` now serves course, submissions, metadata, calibrate (replay), and grading routes with per-assignment state under `data/state/`. 24 unit tests pass offline.
- Found, human agreement: on draft 1 the two raters give the same score on only 40% (rebuttal) to 56% (prompt) of criteria. Draft 1 criterion means run 1.95 to 3.17 out of 4. The `Kappas` sheet reports per-criterion kappas that are near zero or negative for several criteria. The human-human ceiling for this dataset is low, and reported AI-human agreement must be read against it.
- Found, feedback templating: the expert feedback is written from the rubric's score-level descriptors, which is how the descriptors in `course.json` were recovered. But the feedback author is a third person, and the level implied by their sentence tracks the raters' scores only loosely (for example, "all of your sentences are clear" appears for essays whose fluency mean is 2.3). Metadata derived from the feedback text may therefore disagree with the raters it is supposed to predict. Treat the scores, not the feedback, as the alignment target.
- Numbers: no model calls yet.
- Next: experiment 2, rubric-only baseline on chunk 1.

### 2026-11-30 Backend moved from OpenAI to Claude

- Commit: uncommitted at time of writing.
- Change: `backend/app.py` now calls the Anthropic SDK with structured outputs. Dropped temperature, added refusal fallback.
- Validation: 5 backend unit tests pass in offline demo mode. Request shape verified with a mock transport. No live grading call made yet.
- Numbers: none.
- Next: run one live comparison on the synthetic fixtures to confirm end to end.

### 2026-11-30 ArgRewrite V.2 acquired

- Change: dataset copied into `data/argrewrite/`, `data/` added to `.gitignore`.
- Found: per-criterion scores from two raters, which the paper summaries did not make obvious. Expert feedback is structured as strengths and areas to improve.
- Numbers: none.
- Next: generate the writer-level split manifest and a loader that joins essays, scores, and feedback.

## Open questions

- Which human rater, or the average, is the target the aligned grader should match?
- Who writes the metadata in step 3 of the flow: a person reading the disagreements, the model given the disagreements and expert feedback, or the model with a person editing? Plan is to try by hand first, then automate.
- Should draft 2 and draft 3 be graded with the draft 1 expert feedback as context, or treated as independent essays?
- Judge model for feedback quality: same model as the grader or a different one?

## Planned experiments

1. **Loader and split.** Done 2026-12-01, see log.
2. **Round 1 baseline.** Done 2026-12-01, see log. Targets: fluency, conventions, rebuttal, prompt.
3. **Hand-written metadata.** Done 2026-12-01, see log. Comparison arm only.
4. **Model-written metadata.** Done 2026-12-01 via `backend/calibrate.py`, see log. Round 2 done and checked on chunk 3; metadata frozen.
5. **Final test.** Done 2026-12-01, see log. Not to be rerun; any further tuning needs a new held-out set (drafts 2 and 3, or another dataset).
6. **Drafts 2 and 3.** Done 2026-12-01, see log. Whether draft-1 feedback as context helps on them is still open.
7. **Feedback for both graders.** Built 2026-12-01 as a demo feature, not an experiment: a feedback box under each rubric grade on the live paths. No metric by decision.
8. **Short answers.** Done 2026-12-02 on Kimi K3.1 Pro, see log. Aligned MAE 0.41 vs 0.73 rubric-only vs 0.69 grader-vs-grader, over 340 held-out answers.
9. **Cross-model transfer.** Essay test set graded by Kimi K3.1 Pro with the frozen Claude-written metadata. Done 2026-12-02, see log: partial transfer.
10. **Essay on Kimi end to end.** The three-chunk ladder rerun with Kimi writing its own notes. Done 2026-12-02, see log; the essay headline is now from this run, so both datasets are one model and one procedure.
