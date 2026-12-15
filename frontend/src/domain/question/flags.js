export const FLAG_KINDS = {
  retired: {
    label: 'Retired',
    hint: 'The question is no longer valid, for example because a service or feature was retired.',
  },
  wrong_answer: { label: 'Wrong answer', hint: 'The marked answer or the explanation is not correct.' },
  other: {
    label: 'Other',
    hint: 'Something else is wrong, for example unclear wording, a missing image or a wrong area.',
  },
};
/** The label of a flag kind; an unknown kind (newer server) shows as it is. */
export const SYNC_CONFLICT = 'sync_conflict';
export const flagKindLabel = kind => (kind === SYNC_CONFLICT ? 'Sync conflict' : (FLAG_KINDS[kind]?.label ?? kind));

const PROPOSAL_LABELS = {
  type: 'Type',
  stem: 'Question',
  explanation: 'Explanation',
  answer_text: 'Answer text',
  payload: 'Choices and answers',
};
const asText = value => (typeof value === 'string' ? value : JSON.stringify(value, null, 2));

/** The fields of a sync proposal that differ from the question, as current/proposed text. */
export function proposalRows(question, proposal) {
  return Object.entries(proposal.fields)
    .map(([name, value]) => ({
      name,
      label: PROPOSAL_LABELS[name] ?? name,
      current: asText(question[name]),
      proposed: asText(value),
    }))
    .filter(row => row.current !== row.proposed);
}

const MIN_TEXT = 10;
export const MAX_TEXT = 2000;
const OUTCOMES = { open: 'Open', accepted: 'Accepted', denied: 'Denied' };

export const OUTCOME_TONES = { accepted: 'success', denied: 'danger' };

export const outcomeLabel = flag =>
  flag.status === 'accepted' && flag.retired_question ? 'Accepted, question retired' : OUTCOMES[flag.status];

/** Errors by field for the flag form, empty when it can be sent. */
export function validateFlag({ kind, reason, link }) {
  const errors = {};
  const text = reason.trim();
  if (!kind) errors.kind = 'Choose what is wrong.';
  if (text.length < MIN_TEXT) errors.reason = `Explain it in at least ${MIN_TEXT} characters.`;
  else if (text.length > MAX_TEXT) errors.reason = `Keep it under ${MAX_TEXT} characters.`;
  if (link.trim() && !/^https?:\/\/\S+$/i.test(link.trim()))
    errors.link = 'Use a full web address starting with http:// or https://.';
  return errors;
}

/** Errors for answering a flag: a denial needs an explanation, an acceptance does not. */
export function validateResolution({ decision, note }) {
  const text = note.trim();
  if (decision === 'deny' && text.length < MIN_TEXT) return { note: `Explain why in at least ${MIN_TEXT} characters.` };
  if (text.length > MAX_TEXT) return { note: `Keep it under ${MAX_TEXT} characters.` };
  return {};
}
