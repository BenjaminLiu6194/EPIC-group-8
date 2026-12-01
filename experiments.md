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

Planned 80/10/10 on ArgRewrite, split by writer so all three drafts of one student land in the same bucket. Roughly 69 train, 8 validation, 9 test writers. Use a fixed seed and record it here once generated.

| Seed | Train writers | Val writers | Test writers | Manifest path |
|---|---|---|---|---|
| not yet generated | | | | |

## Metrics

- **Score agreement.** Per criterion and total: mean absolute error against human score, exact-match rate, and quadratic weighted kappa. Report against each human rater separately and against their average, since the two raters disagree with each other and that disagreement is the ceiling.
- **Human-human baseline.** Agreement between the `c_` and `m_` raters on the same split, so AI-human agreement has a reference point. The `Kappas` sheet in `scores.xlsx` has the authors' numbers.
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
- Should draft 2 and draft 3 be graded with the draft 1 expert feedback as context, or treated as independent essays?
- How much of the training set does the metadata generator need to see at once? All 69 writers' draft 1 feedback is about 86 short documents, which fits in one prompt.
- Judge model for feedback quality: same model as the grader or a different one?

## Planned experiments

1. **Baseline.** Rubric-only grader on the ArgRewrite test set. Establishes the gap to human scores before any alignment.
2. **Hand-written metadata.** One person reads a sample of training-set feedback and writes 3-5 notes by hand. Checks whether the mechanism moves scores at all before automating it.
3. **Model-written metadata.** Prompt the model with training-set essays, scores, and expert feedback to write the notes itself. Compare against experiment 2.
4. **Validation tuning.** Iterate on the metadata using the validation set only. Do not look at test.
5. **Final test.** One run on the test set with the frozen metadata. Report alongside the human-human baseline.
