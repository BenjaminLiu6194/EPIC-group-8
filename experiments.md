# Experiments

Running log of what we have tested, what we found, and what is next. Add an entry for every run that produces a number, even a bad one. Keep raw outputs out of git; put them under `data/runs/` (ignored) and reference them by path here.

## Goal

Measure whether an AI grader informed by a course's past human grading agrees with human graders more closely than a rubric-only grader does. Primary metric is agreement with human scores on a held-out test set. Secondary metric is feedback quality.

## Setup

**Grader backbone.** Anthropic API through the Python SDK. Default model `claude-opus-5-5`, overridable with `ANTHROPIC_MODEL` in `backend/.env`. Structured JSON output, effort `medium`, adaptive thinking. Two graders share the prompt; the aligned grader additionally receives a list of grading metadata notes.

**Grading metadata.** Currently hand-written notes in `backend/questions.json`. The alignment pipeline that derives them from past graded work is not built yet. Planned forms, per the charter:

1. Grading notes the model writes for itself about patterns in human grading.
2. Modified reference solutions that accept what human graders accepted.
3. Rubric edits that make implicit conventions explicit.

## Datasets

| Name | Location | Size | Scores | Feedback text | Status |
|---|---|---|---|---|---|
| Synthetic fixtures | `backend/questions.json` | 3 questions, 1 example each | hand-written | hand-written note per question | demo only, not for measurement |
| ArgRewrite V.2 | `data/argrewrite/` (gitignored) | 86 writers x 3 drafts = 258 essays | 10 criteria, 1-4 scale, two raters (`c_` and `m_` columns in `meta-data/Scores/scores.xlsx`), total out of 40 | expert feedback on draft 1 only, 86 Word files | downloaded 2026-11-30, not yet split |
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
| not yet generated | 69 | 23 / 23 / 23 | 17 | |

First pass uses draft 1 only, since expert feedback exists only for draft 1 and a writer's three drafts are correlated. Drafts 2 and 3 are a later experiment.

## Alignment flow

Rounds of error analysis on the training chunks.

1. Grade chunk 1 with the rubric-only baseline. Compare to human scores per criterion.
2. Rank criteria by how often and in which direction the AI disagrees with the humans. A disagreement counts when the AI differs from the human by one or more points on the 1-4 scale. Ignore criteria where the AI-human gap is no larger than the gap between the two human raters.
3. Write metadata targeting the top disagreements. Two forms, since ArgRewrite has a rubric but no reference answer:
   - **Notes per criterion.** For example "Evidence: graders awarded 3 when a claim had one relevant direct quotation even if the connection was not spelled out."
   - **Anchor examples.** A training essay excerpt at each score level for a criterion, with its human score.
4. Grade chunk 2 with the aligned grader. If agreement improved on the targeted criteria without regressing elsewhere, keep the metadata. Refine and repeat on chunk 3.
5. Freeze the metadata. Grade the test set once with both graders. That is the headline number.

Improvements between chunks are partly the notes fitting this prompt. That is expected for course-specific alignment, but only the test-set run is reported as the result.

## Metrics

- **Quadratic weighted kappa.** Headline metric. Per criterion and on the total out of 40, AI versus each human rater and versus their average. Weighted so a two-point miss costs more than a one-point miss. Report next to the human-human kappa for the same criterion as the ceiling; the `Kappas` sheet in `scores.xlsx` has the authors' numbers.
- **Spearman rho.** Rank agreement on totals. Catches whether the AI orders essays the same way as humans. Blind to constant bias, so always pair with the signed error below. Coarse on single criteria because of ties on a 4-point scale.
- **Mean signed error and mean absolute error.** Per criterion. Signed error gives the direction of the gap, which decides what a note should say. Absolute error is the plain size of the gap.
- **Exact-match rate.** Per criterion. Easy to explain on demo day.
- **Confidence intervals.** Bootstrap over writers for every test-set number. With 17 test writers the intervals will be wide; do not read differences of a few hundredths as real.
- **Feedback quality.** Not yet defined. Options from the charter: human visual inspection on a sample, or a separate model prompted as a judge comparing AI feedback to the expert feedback.
- **Metadata usage.** How often the aligned grader reports applying each note, and whether applied notes correlate with moving the score toward the human.

## Log

Newest first. One entry per run. Include the commit hash, model, dataset and split, what changed from the previous run, the numbers, and what you concluded.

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

1. **Loader and split.** Script that joins essays, scores, and expert feedback by writer, and writes the seeded 80/20 manifest with training chunks.
2. **Round 1 baseline.** Rubric-only grader on chunk 1, draft 1. Produces the first disagreement table.
3. **Hand-written metadata.** One person reads the chunk 1 disagreements and expert feedback and writes notes or anchors. Checked on chunk 2. Confirms the mechanism moves scores before automating it.
4. **Model-written metadata.** The model is given the same disagreements and feedback and writes the metadata itself. Checked on chunk 2 or 3, compared against experiment 3.
5. **Final test.** One run on the 17 test writers with frozen metadata, both graders, all metrics with bootstrap intervals, next to the human-human ceiling.
6. **Later.** Drafts 2 and 3, and whether draft 1 feedback as context helps on them.
