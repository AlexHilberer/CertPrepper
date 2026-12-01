/** Leitner boxes: 0 never answered, 1 to 5; the server moves a question up on a right answer and back to 1 on a wrong one. */
export const TOP_BOX = 5;

export const MEMORY_GROUPS = [
  { value: 'new', label: 'New', boxes: [0] },
  { value: 'poor', label: 'Poor', boxes: [1, 2] },
  { value: 'medium', label: 'Medium', boxes: [3] },
  { value: 'good', label: 'Good', boxes: [4, 5] },
];

/** How often a question in a box is drawn compared with the others: weak boxes come back more often. */
export const BOX_WEIGHTS = { 0: 3, 1: 8, 2: 4, 3: 2, 4: 1, 5: 0.5 };

/** Questions the person marked as difficult weigh this many times as much in the draw. */
export const MARKED_WEIGHT = 2;

/** `count` as a whole percentage of `total` (0 when there is no total). */
export { percentOf } from '../../shared/lib/format.js';

export const memoryOf = (boxes, number) => boxes[String(number)] ?? 0;

export const memoryGroupOf = box => MEMORY_GROUPS.find(group => group.boxes.includes(box)).value;

/** The result of checking one question: good (all right), wrong (nothing right) or partial. */
export function outcomeOf({ correct, total }) {
  if (correct >= total) return 'good';
  return correct <= 0 ? 'wrong' : 'partial';
}

/** The box a question moves to, as the server does it, so the card can show it at once. */
export function boxAfter(box, outcome) {
  if (outcome === 'good') return Math.min(Math.max(box, 1) + 1, TOP_BOX);
  return outcome === 'partial' ? Math.max(box, 1) : 1;
}

/**
 * The next question number: a weighted draw over `numbers` (weak boxes weigh more), never the one just shown
 * unless it is the only one left. Marked (difficult) questions weigh `MARKED_WEIGHT` times as much. `random` gives
 * numbers from 0 up to 1.
 */
export function pickNext(numbers, boxes, random = Math.random, last = null, marked = []) {
  const pool = numbers.length > 1 ? numbers.filter(number => number !== last) : numbers;
  if (pool.length === 0) return null;
  const weights = pool.map(
    number => BOX_WEIGHTS[memoryOf(boxes, number)] * (marked.includes(number) ? MARKED_WEIGHT : 1),
  );
  let point = random() * weights.reduce((sum, weight) => sum + weight, 0);
  for (let index = 0; index < pool.length; index += 1) {
    point -= weights[index];
    if (point < 0) return pool[index];
  }
  return pool[pool.length - 1];
}

/** The card after `last` in question order (the first when there is no last or it was the final one). */
export function pickInOrder(numbers, last = null) {
  if (numbers.length === 0) return null;
  const at = numbers.indexOf(last);
  return numbers[(at + 1) % numbers.length];
}
