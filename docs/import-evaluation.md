# Import evaluation: gpt-6-luna against gpt-6.1-terra

Which model should read PDFs? The import uses `MODEL_PDF_DEPLOYMENT` (today `gpt-6.1-terra`) for three steps: reading a window of pages, converting a question that is not a plain choice, and turning a picture of text into Markdown. This page compares `gpt-6-luna` with it on the same input. Terra was the reference.

## How it was measured

- **Data.** Nine page ranges of five third-party PDFs (two with a text layer, three that are mostly pictures and carry long discussion threads), 10 to 11 pages each, plus two invented image-only PDFs with long comment threads and 38-sentence explanations (`imports/evaluation/synthetic/make.py`, exact gold). The ranges are split into `dev` (looked at) and `test` (judged once). The PDFs, labels and stored reads stay outside the repository because the content is not ours.
- **Gold.** Two independent labellers (fresh agents that saw only the page images, no pipeline output) transcribed each test range; a field counts only where both agree (agreement 0.9 to 1.0 on all fields except the site answer of one range, 0.6, which is left out there). Dev ranges have one labeller. Edge questions (cut by the range) are not counted as missing.
- **Run.** The window read runs on 7-page windows with a 2-page overlap, as in production, through the same functions an import calls. Each model reads the test ranges three times. Nothing is cached between models: the pages come from rendered files, not the import's blob store.
- **Verdict.** A difference of 0.05 or less is neither better nor worse.

## Result: reading windows (test, 44 questions, 3 runs per model)

| Measure                              |   Terra |   Luna | Difference | Verdict |
| ------------------------------------ | ------: | -----: | ---------: | ------- |
| Questions found / spurious           |  44 / 0 | 44 / 0 |          0 | same    |
| Question text identical (>= 0.9)     |   0.727 |  0.674 |     -0.053 | edge    |
| Options identical                    |   0.954 |  0.977 |     +0.023 | same    |
| Site answer                          |   0.966 |  0.974 |     +0.009 | same    |
| Community answer / share             |   0.992 |  1.000 |     +0.008 | same    |
| Explanation                          |   0.932 |  0.939 |     +0.008 | same    |
| Question type                        |   0.727 |  0.727 |      0.000 | same    |
| Questions that change between runs   |   0.105 |  0.211 |     +0.105 | worse   |
| Output tokens, all windows           |  28.5 k | 42.4 k |       +49% | worse   |
| Time of all windows, summed          |   267 s |  513 s |       +92% | worse   |
| Failed windows, "cut off" errors     |       0 |      0 |          0 | same    |

Both models find every question and invent none; answers, options and explanations are within the band. Luna's question text matches the gold slightly less often (0.636 to 0.705 over its three runs against Terra's constant 0.727, the difference sits at the edge of the band), changes more between repeated runs (8 against 4 of 38 questions) and writes about half as many output tokens more. The two synthetic discussion PDFs (14 and 8 questions, threads longer than a window, comments that contradict the site, quoted question numbers) did not separate the models: both read the answer key and the community vote correctly every time.

The `dev` ranges agree: Terra 0.761 and Luna 0.739 question text, answer and explanation equal.

## Result: converter and pictures (agreement, not accuracy)

The converter step has no gold in these ranges, so the two models are compared on the same frozen questions (the first Terra read), 23 questions (dev and test) that need the converter: the chosen question type is the same in 21 of 23 (12 of 12 on test); the question text differs in length more often than in content (Luna writes longer text for hotspot questions). The picture step ran on 44 pictures: Terra accepted 16, Luna 18 (the step only accepts pictures it is 90% sure are text); the decision was the same for 42 of 44 and the Markdown is the same wherever both accepted a picture on test (13 of 13). With these sample sizes no difference can be shown.

## What it means

- Luna does the reading as well as Terra on answer keys, options, explanations and case studies, but is not better anywhere, it is less stable between runs and slower and wordier in this setup. Whether it is cheaper depends on the price per token, which is not part of these numbers.
- Decision: the local stack reads PDFs with `gpt-6-luna` (`MODEL_PDF_DEPLOYMENT` in `deployment/local/.env`), switched after this evaluation; Terra remains the measured reference.

## Limits

- 44 test questions: one question is 2 points; the band is 5. The ranges were picked by hand, not drawn at random; the long ExamTopics-style discussion pages hold only 4 to 7 questions per 10 pages.
- The labellers and the pipeline are different model families, but both are models; hotspot answers and "the explanation" of a discussion page are interpretations (those fields have the lowest agreement).
- The converter and picture steps are measured only against each other.
- About 3.2 M tokens were used.

## Reproduce

Runs and results (numbers only) are in MLflow, experiment `certprepper-import-evaluation`: test runs `f9153b167f9c471593d1377c05a5256f` (Terra) and `0216f6e502664f15a7dfe59c3ca440f8` (Luna), dev runs `b6cccfe5225147ba8bfc88c710e6aa5d` and `c7ccf12129844829a606ab7a817a33cb`. The commands are in [`backend/exams/imports/evaluation/`](../backend/exams/imports/evaluation/README.md).
