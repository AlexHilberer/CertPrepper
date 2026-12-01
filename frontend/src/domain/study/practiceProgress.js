import { percentOf } from '../../shared/lib/format.js';

/** Shares of an exam answered and answered correctly, for the progress panel. */
export function describeProgress({ total, answered, correct }) {
  return { percentDone: percentOf(answered, total), percentCorrect: percentOf(correct, answered) };
}
