import { MEMORY_GROUPS, memoryGroupOf } from '../../domain/study/leitner.js';
import { percentOf } from '../../shared/lib/format.js';

export const MODES = [
  { value: 'practice', label: 'Practice' },
  { value: 'exam', label: 'Exam' },
  { value: 'cards', label: 'Index cards' },
];

const NONE = [0, 0, 0];

/** The `[good, partial, wrong]` counts of a mode, zero when it was never used. */
export const countsOf = (bucket, mode) => bucket?.[mode] ?? NONE;

export const answeredIn = counts => counts[0] + counts[1] + counts[2];

/** Share of good answers in whole percent; 0 when nothing was answered. */
export function percentGood(counts) {
  const total = answeredIn(counts);
  return percentOf(counts[0], total);
}

/** One tile per mode: counts, total, share good and the bar widths (percent of all answers). */
export function modeTiles(totals) {
  return MODES.map(({ value, label }) => {
    const counts = countsOf(totals, value);
    const total = answeredIn(counts);
    const share = count => (total === 0 ? 0 : (count / total) * 100);
    return {
      mode: value,
      label,
      good: counts[0],
      partial: counts[1],
      wrong: counts[2],
      total,
      percent: percentGood(counts),
      widths: { good: share(counts[0]), partial: share(counts[1]), wrong: share(counts[2]) },
    };
  });
}

/** New, Poor, Medium and Good counts over all questions; New is every question without a box. */
export function boxDistribution(boxes, questionCount) {
  const counts = { new: 0, poor: 0, medium: 0, good: 0 };
  let withBox = 0;
  for (const box of Object.values(boxes)) {
    if (box > 0) {
      counts[memoryGroupOf(box)] += 1;
      withBox += 1;
    }
  }
  counts.new = Math.max(questionCount - withBox, 0);
  return MEMORY_GROUPS.map(({ value, label }) => ({ value, label, count: counts[value] }));
}
