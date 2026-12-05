import { shuffleQuestion } from '../../domain/question/shuffleOptions.js';
import { MEMORY_GROUPS, boxAfter, memoryGroupOf, memoryOf, outcomeOf, percentOf } from '../../domain/study/leitner.js';

export const EMPTY_COUNTS = { seen: 0, good: 0, partial: 0, wrong: 0 };

const OUTCOME_TEXT = { good: 'Good', partial: 'Partly right', wrong: 'Wrong' };

/** The two ratings of a card that cannot be graded (the solution is only shown). */
export const SELF_RATINGS = [
  { label: 'I was right', result: { correct: 1, total: 1 } },
  { label: 'I was wrong', result: { correct: 0, total: 1 } },
];

/** What the record already holds of the index cards for these questions: the card results and which were seen. */
export function savedCounts(stats, numbers) {
  const saved = { good: 0, partial: 0, wrong: 0, seen: new Set() };
  for (const number of numbers) {
    const [good = 0, partial = 0, wrong = 0] = stats[String(number)]?.cards ?? [];
    if (good + partial + wrong === 0) continue;
    saved.good += good;
    saved.partial += partial;
    saved.wrong += wrong;
    saved.seen.add(number);
  }
  return saved;
}

/** The numbers of the strip: the saved state plus this session; `offset` is the part of the session that the record already holds (a resumed session). */
export function stripCounts(saved, sessionSeen, counts, offset = EMPTY_COUNTS) {
  return {
    seen: new Set([...saved.seen, ...sessionSeen]).size,
    good: saved.good + counts.good - offset.good,
    partial: saved.partial + counts.partial - offset.partial,
    wrong: saved.wrong + counts.wrong - offset.wrong,
  };
}

/** The card as shown for one draw: its answer options mixed anew each time the card comes up (no seed: as it is). */
export const mixedCard = (question, seed, drawId) =>
  question && seed ? shuffleQuestion(question, `${seed}:${drawId}`) : question;

export const countResult = (counts, outcome) => ({ ...counts, seen: counts.seen + 1, [outcome]: counts[outcome] + 1 });

/** A corrected result replaces the earlier one without counting another card. */
export const recountResult = (counts, from, to) =>
  from === to ? counts : { ...counts, [from]: counts[from] - 1, [to]: counts[to] + 1 };

/** What a card's result becomes in the session: the box before it, the outcome and the box after it. */
export function resultOf(boxes, number, result) {
  const previousBox = memoryOf(boxes, number);
  const outcome = outcomeOf(result);
  return { number, previousBox, outcome, box: boxAfter(previousBox, outcome) };
}

/** The same card re-reported as `outcome`, keeping the box it had before the first report. */
export const correctedResult = (reported, outcome) => ({
  ...reported,
  outcome,
  box: boxAfter(reported.previousBox, outcome),
});

export function resultLine({ outcome, box }, isRemembered = true) {
  return isRemembered ? `${OUTCOME_TEXT[outcome]} · box ${box} of 5` : OUTCOME_TEXT[outcome];
}

/** The corrections offered for an outcome; `result` is what is reported again (with `replace`). */
export function adjustments(outcome) {
  const knew = { label: 'I actually knew it', outcome: 'good', result: { correct: 1, total: 1 } };
  const didNot = { label: 'I did not really know it', outcome: 'wrong', result: { correct: 0, total: 1 } };
  if (outcome === 'wrong') return [knew];
  return outcome === 'good' ? [didNot] : [knew, didNot];
}

/** How many of the pool's questions are New, Poor, Medium and Good. */
export function poolDistribution(numbers, boxes) {
  const counts = Object.fromEntries(MEMORY_GROUPS.map(group => [group.value, 0]));
  for (const number of numbers) counts[memoryGroupOf(memoryOf(boxes, number))] += 1;
  return MEMORY_GROUPS.map(group => ({
    value: group.value,
    label: group.label,
    count: counts[group.value],
    percent: percentOf(counts[group.value], numbers.length),
  }));
}
