import { TYPE_LABELS } from '../../domain/question/questionTypes.js';

export const PAGE_SIZE = 10;
export const MIN_SEARCH = 3;
export const DEFAULT_PRESET = 'unverified';

/** `needsCheck` marks the preset that only makes sense for exams whose provider can be checked. */
export const PRESETS = [
  {
    id: 'unverified',
    label: 'Needs review',
    describe: 'Questions nobody has verified yet, including ones the verifier changed.',
    empty: 'Nothing left to verify.',
  },
  {
    id: 'problems',
    label: 'No area or reveal-only',
    describe:
      'Questions with no area, or that cannot be graded automatically (reveal only). Fix them, or accept them as they are.',
    empty: 'No open problems.',
  },
  {
    id: 'retired',
    label: 'Retired',
    describe: 'Questions taken out of practice; they stay here until reactivated or deleted.',
    empty: 'No retired questions.',
  },
  {
    id: 'verifier',
    label: 'Verifier',
    describe: 'What the verifier found when it checked questions against the documentation.',
    needsCheck: true,
  },
  { id: 'all', label: 'All', describe: 'Every question that is not retired.', empty: 'No question matches.' },
];

/** The verifier's states and the backend query each one means (`verdict` null keeps the chosen check results). */
export const VERIFIER_STATES = [
  {
    id: 'findings',
    label: 'Needs a look',
    describe: 'Checked and found outdated, with a different answer or ambiguous.',
    empty: 'The checks found nothing to look at.',
    query: { preset: 'findings', verdict: null },
  },
  {
    id: 'unchecked',
    label: 'Not checked',
    describe: 'Not checked yet, the last check failed, or the question changed since.',
    empty: 'Every question is checked.',
    query: { preset: 'unchecked', verdict: null },
  },
  {
    id: 'ok',
    label: 'Still correct',
    describe: 'Checked against the documentation and still correct.',
    empty: 'No question is marked still correct.',
    query: { preset: 'all', verdict: ['ok'] },
  },
  {
    id: 'all',
    label: 'All',
    describe: 'Every question that is not retired, checked or not, also those that cannot be checked.',
    empty: 'No question matches.',
    query: { preset: 'all', verdict: null },
  },
];
export const DEFAULT_VERIFIER_STATE = 'findings';

export const PROBLEM_LABELS = { no_area: 'No area', reveal_only: 'Reveal only' };
export const STATES = [
  ['open', 'Open'],
  ['accepted', 'Accepted'],
  ['all', 'Open and accepted'],
];
export const TYPES = Object.entries(TYPE_LABELS);

/** Old links name the two verifier states as presets of their own. */
const LEGACY_VERIFIER_PRESETS = { unchecked: 'unchecked', findings: 'findings' };

export const presetOf = text =>
  text in LEGACY_VERIFIER_PRESETS ? 'verifier' : (PRESETS.find(item => item.id === text)?.id ?? DEFAULT_PRESET);

/** The verifier state of the address: `preset=unchecked|findings` of old links, else the `check` param. */
export const verifierStateOf = (presetText, checkText) =>
  LEGACY_VERIFIER_PRESETS[presetText] ??
  (VERIFIER_STATES.some(item => item.id === checkText) ? checkText : DEFAULT_VERIFIER_STATE);

/** One line for an empty list; a narrowed list says how to widen it. */
export function emptyText(preset, verifierState, isNarrowed = false) {
  if (isNarrowed) return 'No question matches. Clear the search or the filters to see more.';
  return preset === 'verifier'
    ? VERIFIER_STATES.find(item => item.id === verifierState).empty
    : PRESETS.find(item => item.id === preset).empty;
}

/** The presets to offer: the check ones only when something is (or can be) checked in the scope, or one is open. */
export function visiblePresets(counts, summary, active) {
  const isCheckable = Boolean(summary?.checkable) || (counts?.unchecked ?? 0) > 0 || (counts?.findings ?? 0) > 0;
  return PRESETS.filter(item => !item.needsCheck || isCheckable || item.id === active);
}

/** Why a search cannot run yet, or an empty string. */
export const searchHint = (text, exam) =>
  !exam && text.trim() && text.trim().length < MIN_SEARCH
    ? `Type at least ${MIN_SEARCH} characters to search all exams.`
    : '';

/** The URL params of the tab as the browse request wants them; a too short cross-exam search is left out. */
export function browseRequest({ get, getAll, page }) {
  const exam = get('exam');
  const preset = presetOf(get('preset'));
  const q = searchHint(get('q'), exam) ? '' : get('q');
  const verifier = VERIFIER_STATES.find(item => item.id === verifierStateOf(get('preset'), get('check'))).query;
  return {
    exam,
    q,
    preset: preset === 'verifier' ? verifier.preset : preset,
    area: exam ? getAll('area') : [],
    type: getAll('type'),
    verdict: preset === 'verifier' && verifier.verdict ? verifier.verdict : getAll('verdict'),
    ...(preset === 'problems'
      ? { problem: get('problem'), state: STATES.some(([id]) => id === get('state')) ? get('state') : 'open' }
      : {}),
    page,
    pageSize: PAGE_SIZE,
  };
}

/** The URL params of the tab as the overview endpoint wants them: the scope its counts are about. */
export const overviewRequest = ({ get, getAll }) => {
  const exam = get('exam');
  return { exam, area: exam ? getAll('area') : [], type: getAll('type'), verdict: getAll('verdict') };
};

/** The problem chips of a row. */
export const headProblems = problems => problems.filter(problem => !problem.accepted);

/** One browse result as the list row and the panel expect it: exam and problems sit on the question. */
export const rowQuestion = result => ({
  ...result.question,
  exam_slug: result.exam_slug,
  exam_code: result.exam_code,
  provider_slug: result.provider_slug,
  problems: result.problems ?? result.question.problems ?? [],
});

export const editUrl = result =>
  `/${result.provider_slug}/${result.exam_slug}/questions/${result.question.id}/edit?review=1`;

const PRESET_OF_KIND = { unverified: DEFAULT_PRESET, problems: 'problems', retired: 'retired', checks: 'verifier' };

/** The params for the Questions tab from an old `kind=` list link (unverified, problems, retired, checks), else null. */
export function migrateKind(params) {
  const preset = PRESET_OF_KIND[params.get('kind')];
  if (!preset) return null;
  const next = new URLSearchParams(params);
  next.set('kind', 'questions');
  if (preset === DEFAULT_PRESET) next.delete('preset');
  else next.set('preset', preset);
  if (params.get('kind') === 'checks') next.set('check', 'unchecked');
  return next;
}
