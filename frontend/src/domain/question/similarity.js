import { draftToSubmission } from './draftConvert.js';

const MIN_STEM_LENGTH = 15;
export const DEFAULT_THRESHOLDS = { threshold: 0.85, strong_threshold: 0.93 };
export const INITIAL_SIMILAR_STATE = { status: 'idle', results: [], thresholds: DEFAULT_THRESHOLDS };

/** The request for the similar-question search; an edit passes its own number so it does not match itself. */
export function similarityBody(draft, excludeNumber) {
  const { type, stem, answer_text, payload } = draftToSubmission(draft);
  const panelId = draft.panelMode === 'existing' ? String(draft.panelId ?? '') : '';
  return {
    type,
    stem,
    answer_text,
    payload,
    panel_id: panelId,
    ...(excludeNumber ? { exclude_number: excludeNumber } : {}),
  };
}

/** Only the text that matters, so edits to area, explanation or panel do not search again. */
export const similarityKey = ({ type, stem, answer_text, payload, panel_id }) =>
  JSON.stringify([type, stem, answer_text, payload, panel_id]);

/** A question in a case study or scenario that is still being written has nothing to be compared with. */
export const isSearchable = (body, draft) => body.stem.trim().length >= MIN_STEM_LENGTH && draft?.panelMode !== 'new';

export const matchBand = (score, thresholds) => (score >= thresholds.strong_threshold ? 'strong' : 'similar');

export function matchLabel(score, thresholds) {
  const percent = `${Math.round(score * 100)}%`;
  return matchBand(score, thresholds) === 'strong' ? `${percent} · Very likely a duplicate` : `${percent} match`;
}

/** The best match that is strong enough to ask before saving, or null. */
export function strongMatch({ status, results, thresholds }) {
  if (status !== 'ready') return null;
  return (
    results.filter(match => matchBand(match.score, thresholds) === 'strong').sort((a, b) => b.score - a.score)[0] ??
    null
  );
}

/**
 * Events: `idle`, `checking`, `unavailable` (with the server's reason when it gave one, a 503), `answer` (with the server's response). A disabled
 * search stays disabled.
 */
export function similarReducer(state, event) {
  if (state.status === 'disabled') return state;
  switch (event.type) {
    case 'idle':
      return { ...state, status: 'idle', results: [] };
    case 'checking':
      return { ...state, status: 'checking' };
    case 'unavailable':
      return { ...state, status: 'unavailable', results: [], reason: event.reason ?? '' };
    case 'answer': {
      const thresholds = {
        threshold: event.response.threshold ?? state.thresholds.threshold,
        strong_threshold: event.response.strong_threshold ?? state.thresholds.strong_threshold,
      };
      if (!event.response.enabled) return { status: 'disabled', results: [], thresholds };
      return { status: 'ready', results: event.response.results, thresholds };
    }
    default:
      return state;
  }
}

const COMPARE_LIMIT = 3;

/** The three most likely matches (best first) and the one shown next to the draft: the chosen one, else the best. */
export function compareChoices(results, selectedId) {
  const top = [...results].sort((a, b) => b.score - a.score).slice(0, COMPARE_LIMIT);
  return { top, selected: top.find(match => match.question.id === selectedId) ?? top[0] ?? null };
}

/**
 * What the Compare tab should show: how many matches and how loud to be (none, similar, strong);
 * count is null until the check is done.
 */
export function compareCue(similar) {
  if (similar.status !== 'ready') return { count: null, level: 'none' };
  const count = similar.results.length;
  return { count, level: strongMatch(similar) ? 'strong' : count > 0 ? 'similar' : 'none' };
}
