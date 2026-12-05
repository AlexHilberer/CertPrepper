import { queryOfSelection } from '../../domain/study/filterGroups.js';
import { memoryGroupOf, percentOf } from '../../domain/study/leitner.js';

/** The route of each study mode below the exam page. */
const MODE_PATHS = { practice: 'questions', cards: 'cards', exam: 'exam' };

/** A mode's address, optionally with the filter it starts with in the query. */
export const modeUrl = (examUrl, mode, selection = {}) => {
  const query = queryOfSelection(selection);
  return `${examUrl}/${MODE_PATHS[mode]}${query ? `?${query}` : ''}`;
};

/** Good, Medium and Poor (and the rest, new) as counts and whole percentages of `total` questions. */
export function memoryShares(boxes, total) {
  const counts = { good: 0, medium: 0, poor: 0 };
  for (const box of Object.values(boxes)) if (box > 0) counts[memoryGroupOf(box)] += 1;
  return ['good', 'medium', 'poor'].map(key => {
    const count = Math.min(total, counts[key]);
    return { key, count, percent: percentOf(count, total) };
  });
}
