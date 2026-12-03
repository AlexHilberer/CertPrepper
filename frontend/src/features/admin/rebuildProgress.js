import { percentOf, pluralize } from '../../shared/lib/format.js';
/** Exams that still have work for a rebuild: everything, or only PDFs that are outdated, missing or failed. */
export function examsToQueue(rows, mode, onlySlug = null) {
  const needsWork = exam => exam.variants.some(variant => ['outdated', 'missing', 'failed'].includes(variant.state));
  return rows
    .filter(exam => (onlySlug ? exam.slug === onlySlug : mode === 'all' || needsWork(exam)))
    .map(exam => exam.slug);
}

/** Keys of the PDFs a rebuild of `mode` queues for one exam row: all of them, or the outdated, missing and failed ones. */
export function queuedKeys(exam, mode) {
  return exam.variants
    .filter(variant => mode === 'all' || ['outdated', 'missing', 'failed'].includes(variant.state))
    .map(variant => variant.key);
}

/** The list with the PDFs just queued shown as building at once, before the next list arrives. */
export function withBuilding(rows, keys) {
  if (keys.size === 0) return rows;
  return rows.map(exam => ({
    ...exam,
    variants: exam.variants.map(variant => (keys.has(variant.key) ? { ...variant, state: 'building' } : variant)),
  }));
}

/** How far a rebuild is: `queued` PDFs were queued this session, `building` of them are still waiting or running. */
export function rebuildProgress(queued, building) {
  const total = Math.max(queued, building);
  const done = total - building;
  return { total, done, percent: percentOf(done, total), isRunning: building > 0 };
}

export const initialRebuild = { queued: 0, queue: null, finished: null };

/**
 * Rebuild bookkeeping: `queued` PDFs were handed to the worker this session and stay counted until a fresh
 * list shows nothing building; only then does `finished` (with the number of failed PDFs) appear.
 */
export function rebuildReducer(state, action) {
  switch (action.type) {
    case 'queue-started':
      return { ...state, queue: { done: 0, total: action.total }, finished: null };
    case 'queue-step':
      return { ...state, queue: { ...state.queue, done: action.done }, queued: state.queued + action.queued };
    case 'queue-ended':
      return { ...state, queue: null };
    case 'one-queued':
      return { ...state, queued: state.queued + 1, finished: null };
    case 'refetched':
      if (state.queued === 0 || state.queue || action.building > 0) return state;
      return { queued: 0, queue: null, finished: { failed: action.failed } };
    default:
      return state;
  }
}

export function finishedMessage({ failed }) {
  return failed
    ? `Finished. ${pluralize(failed, 'PDF', ['is', 'are'])} in a failed state; open its exam to see why.`
    : 'Finished. Every PDF is up to date.';
}
