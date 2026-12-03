export const STATE_LABELS = {
  ready: 'Up to date',
  outdated: 'Outdated',
  building: 'Building',
  missing: 'Not built yet',
  failed: 'Failed',
};

export const STATE_CHIP = { ready: 'success', failed: 'danger', outdated: 'primary' };

export const CONTENT_LABELS = {
  questions: 'Questions only',
  solutions: 'With solutions',
  explained: 'With explanations',
};

const PLACEMENT_TEXT = {
  case_studies: { appendix: 'Case studies in an appendix', inline: 'Case studies with each question' },
  scenarios: { appendix: 'Scenarios in an appendix', inline: 'Scenarios with each question' },
};

/** The placements a PDF variant was built with; kinds the exam does not have are left out. */
export function placementNotes(variant) {
  return ['case_studies', 'scenarios'].filter(kind => variant[kind]).map(kind => PLACEMENT_TEXT[kind][variant[kind]]);
}

export function countStates(variants) {
  const counts = { ready: 0, outdated: 0, building: 0, missing: 0, failed: 0 };
  for (const variant of variants) counts[variant.state] += 1;
  return counts;
}

const CONTENT_OF = (solutions, explanations) => (solutions ? (explanations ? 'explained' : 'solutions') : 'questions');

/** The pre-built PDF that matches the chosen options, if the exam offers one. */
export function findVariant(variants, { solutions, explanations, caseStudies, scenarios }) {
  const content = CONTENT_OF(solutions, explanations);
  return variants.find(
    variant =>
      variant.content === content &&
      (variant.case_studies ?? caseStudies) === caseStudies &&
      (variant.scenarios ?? scenarios) === scenarios,
  );
}

export const isBuilding = variants => variants.some(variant => variant.state === 'building');

/** The states worth a chip in an exam's summary line, in display order. */
export function summaryStates(variants) {
  const counts = countStates(variants);
  return ['outdated', 'missing', 'failed', 'building']
    .filter(state => counts[state])
    .map(state => [state, counts[state]]);
}

export const UNVERIFIED_MODES = [
  ['none', 'None'],
  ['own', 'Only mine'],
  ['all', 'All'],
];

/** The `unverified` query value of the exports list for a mode (none is the default and sends nothing). */
export const unverifiedQuery = mode => ({ own: 'own', all: '1' })[mode];

/** PDFs with unverified questions are built when someone asks, not ahead of time. */
export const isBuiltOnRequest = mode => mode !== 'none';

/**
 * What a PDF built on request offers: wait while it is built, download a current one (exporting again is
 * secondary), export again when the file is outdated (the earlier build stays downloadable) or export the first one.
 */
export function onRequestAction(variant) {
  if (!variant) return 'none';
  if (variant.state === 'building') return 'building';
  if (variant.url && variant.state === 'ready') return 'download';
  return variant.url ? 'rebuild' : 'build';
}
