import { pluralize } from '../../shared/lib/format.js';
import { matchBand, matchLabel } from '../../domain/question/similarity.js';
import { draftToSubmission, questionToDraft } from '../../domain/question/draftConvert.js';

export const STATUS_LABELS = {
  created: 'Uploading',
  uploading: 'Uploading',
  uploaded: 'Choose the exam',
  processing: 'Processing',
  review: 'Ready to review',
  committing: 'Adding questions',
  done: 'Done',
  failed: 'Failed',
  cancelled: 'Cancelled',
};

export const STATUS_TONES = { done: 'success', failed: 'danger', review: 'primary', uploaded: 'warning' };

export const FILTERS = [
  { id: 'attention', label: 'Needs attention' },
  { id: 'duplicate', label: 'Possible duplicates' },
  { id: 'clean', label: 'Clean' },
  { id: 'reveal', label: 'Reveal only' },
  { id: 'incomplete', label: 'Incomplete' },
  { id: 'accepted', label: 'To add' },
  { id: 'discarded', label: 'Discarded' },
  { id: 'added', label: 'Added' },
];

/**
 * A job is running while it processes or commits, and while the worker applies a bulk decision (a
 * review with a stage).
 */
export const isRunning = job =>
  job.status === 'processing' || job.status === 'committing' || (job.status === 'review' && Boolean(job.stage));

/** Counts per filter from the job's summary (categories count only undecided candidates). */
export function filterCounts(counts = {}) {
  return Object.fromEntries(FILTERS.map(({ id }) => [id, counts[id] ?? 0]));
}

/**
 * The tab to open first: the first one, in the order of the list, that has questions in it (the
 * reveal-only tab cuts across the others, so it is never the first).
 */
export const firstFilterWithItems = counts =>
  FILTERS.find(({ id }) => id !== 'reveal' && id !== 'incomplete' && (counts?.[id] ?? 0) > 0)?.id ?? FILTERS[0].id;

export const PAGE_SIZES = [10, 25, 50];

const FIELD_LABELS = {
  stem: 'Question text',
  area_id: 'Area',
  type: 'Type',
  explanation: 'Explanation',
  answer_text: 'Answer',
  panel: 'Case study or scenario',
  images: 'Images',
  commit: 'Adding',
};

const PART_LABELS = {
  answers: 'Correct answers',
  choices: 'Choice',
  blanks: 'Dropdown',
  slots: 'Drop target',
  statements: 'Statement',
  items: 'Item',
  template: 'Template',
  templateMode: 'Template mode',
  columns: 'Columns',
};

/** `payload.blanks.2.options` reads "Dropdown 3 options"; numbers are shown from 1. */
function fieldLabel(path) {
  const [head, ...rest] = path.split('.');
  if (head !== 'payload') return FIELD_LABELS[head] ?? head;
  return (
    rest.map(part => (/^\d+$/.test(part) ? String(Number(part) + 1) : (PART_LABELS[part] ?? part))).join(' ') ||
    'Answers'
  );
}

/** Short labelled chips for what a reviewer should look at: problems, duplicates, notes. */
export function issueChips(item, thresholds) {
  const chips = Object.entries(item.errors).map(([path, message]) => ({
    text: `${fieldLabel(path)}: ${message}`,
    tone: 'danger',
  }));
  if (item.check) chips.unshift({ text: `Discarded: ${item.check}`, tone: 'warning' });
  const top = item.matches[0];
  if (top && top.score >= thresholds.threshold)
    chips.push({
      text: matchLabel(top.score, thresholds),
      tone: matchBand(top.score, thresholds) === 'strong' ? 'danger' : 'warning',
    });
  if (item.retired) chips.push({ text: 'Marked retired in the file', tone: 'warning' });
  if (item.edited) chips.push({ text: 'Edited', tone: 'neutral' });
  return [...chips, ...item.issues.map(text => ({ text, tone: 'warning' }))];
}

/** The edit dialog's form state for a candidate; its case study or scenario is not edited there. */
export function candidateDraft(item) {
  return questionToDraft({ ...candidateQuestion(item), area_id: item.draft.area_id || null, panel: null });
}

/** What the edit dialog sends for a candidate: the edited fields, with its new case study or scenario kept. */
export function candidateSubmission(item, draft) {
  return { ...draftToSubmission(draft), panel_id: null, new_panel: item.draft.new_panel ?? null };
}

/** The candidate in the shape QuestionCard renders; nothing on it can be changed from the card. */
export function candidateQuestion(item) {
  const { preview } = item;
  return {
    id: `import-${item.index}`,
    number: item.index + 1,
    type: preview.type,
    status: 'Unverified',
    area: preview.area,
    stem: preview.stem,
    explanation: preview.explanation,
    answer_text: preview.answer_text,
    payload: preview.payload,
    flags: {},
    panel: preview.panel
      ? {
          id: `import-panel-${item.index}`,
          kind: preview.panel.kind,
          title: preview.panel.title ?? '',
          html: '',
          markdown: preview.panel.markdown ?? '',
        }
      : null,
    retired: item.retired,
    can_edit: false,
    can_delete: false,
    can_verify: false,
  };
}

export const canCommit = counts => (counts?.accepted ?? 0) > 0;

export function commitLabel(counts, examCode) {
  const number = counts?.accepted ?? 0;
  return `Add ${pluralize(number, 'question')}${examCode ? ` to ${examCode}` : ''}`;
}

/** What the processing step says: the worker's stage, or a plain default per status. */
export function progressText(job) {
  if (job.status === 'processing') return job.stage || 'Reading the file';
  if (job.status === 'committing') return job.stage || 'Adding the accepted questions';
  if (job.status === 'review' && job.stage) return job.stage;
  return STATUS_LABELS[job.status] ?? job.status;
}

/** A new exam is proposed when the job has no exam yet; only admins can approve it. */
export const needsApproval = job => !job.exam;

/** Adds `amount` to a count in place, never below 0. */
const bump = (counts, key, amount) => {
  counts[key] = Math.max(0, (counts[key] ?? 0) + amount);
};

const countsInRevealTab = decision => decision === 'pending' || decision === 'accepted';

/**
 * The job's counts after one candidate changes its decision, counted the way the server's summary
 * counts them (categories only among the undecided).
 */
export function applyDecision(counts, item, decision) {
  if (item.decision === decision) return counts;
  const next = { ...counts };
  bump(next, item.decision, -1);
  bump(next, decision, 1);
  if (item.decision === 'pending') bump(next, item.category, -1);
  if (decision === 'pending') bump(next, item.category, 1);
  if (item.draft?.type === 'answer_reveal') {
    if (countsInRevealTab(item.decision)) bump(next, 'reveal', -1);
    if (countsInRevealTab(decision)) bump(next, 'reveal', 1);
  }
  return next;
}

/**
 * The job's counts after an undecided candidate moves to another category (an area change can make
 * it clean); decided candidates are not counted by category.
 */
export function applyCategory(counts, item, category) {
  if (item.decision !== 'pending' || item.category === category) return counts;
  const next = { ...counts };
  bump(next, item.category, -1);
  bump(next, category, 1);
  return next;
}

/**
 * Whether a candidate (as shown, with changes made here) still belongs to a tab; the same rules as
 * the server's filters.
 */
export function belongsToFilter(item, filter) {
  const isPending = item.decision === 'pending';
  if (filter === 'attention' || filter === 'duplicate' || filter === 'clean')
    return isPending && item.category === filter;
  if (filter === 'reveal') return item.draft?.type === 'answer_reveal' && (isPending || item.decision === 'accepted');
  if (filter === 'incomplete') return Boolean(item.check) && item.decision !== 'added';
  return item.decision === filter;
}

/**
 * A candidate as the screen shows it: the server's copy with the changes made here and not yet
 * reloaded (decision, area and what the area change did to its category and problems).
 */
export function shownItem(item, decision, areaChange) {
  if (!decision && !areaChange) return item;
  return {
    ...item,
    ...(decision ? { decision } : {}),
    ...(areaChange
      ? {
          draft: { ...item.draft, area_id: areaChange.areaId },
          ...(areaChange.category ? { category: areaChange.category, errors: areaChange.errors } : {}),
        }
      : {}),
  };
}

const BULK = {
  accept_clean: { decision: 'accepted', category: 'clean', covers: () => true },
  discard_duplicates: {
    decision: 'discarded',
    category: 'duplicate',
    covers: (item, thresholds) => Math.max(0, ...item.matches.map(match => match.score)) >= thresholds.strong_threshold,
  },
};

/**
 * What a bulk action will decide for this candidate, or null when it leaves it alone (only
 * undecided candidates of its category, duplicates only when very likely).
 */
export function bulkDecision(item, operation, thresholds) {
  const { decision, category, covers } = BULK[operation];
  return item.decision === 'pending' && item.category === category && covers(item, thresholds) ? decision : null;
}

/**
 * The job's counts once a bulk action has decided `queued` candidates (the server's summary
 * replaces them when it is done).
 */
export function applyBulk(counts, operation, queued) {
  const { decision, category } = BULK[operation];
  const next = { ...counts };
  bump(next, 'pending', -queued);
  bump(next, category, -queued);
  bump(next, decision, queued);
  return next;
}

const INTERRUPTED_AFTER_MS = 2 * 60 * 1000;

/**
 * An upload that has sent no piece for two minutes (every piece refreshes `updated_at`) was cut
 * off; the server removes it after half an hour.
 */
export const isInterrupted = (job, now = Date.now()) =>
  job.status === 'uploading' && now - Date.parse(job.updated_at) > INTERRUPTED_AFTER_MS;

/** Which exam an import is for: the chosen one, the new one it proposes (with its new provider), or none yet. */
export function examLabel(job, { withProvider = false } = {}) {
  if (job.exam) return `Exam ${job.exam}`;
  const { code, provider_name: provider } = job.new_exam ?? {};
  if (!code) return 'No exam chosen yet';
  return `New exam ${code}${withProvider && provider ? ` (new provider ${provider})` : ''}`;
}

/** A failed import that waits for the monthly model budget: it carries on by itself, so it is shown as a notice. */
export const isBudgetPause = job => job.status === 'failed' && job.reason === 'budget';

/** The status as the list shows it. */
export function listedStatus(job, now = Date.now()) {
  if (isInterrupted(job, now)) return { label: 'Interrupted', tone: 'warning' };
  return { label: STATUS_LABELS[job.status] ?? job.status, tone: STATUS_TONES[job.status] ?? 'neutral' };
}

export const STEPS = [
  { id: 'upload', label: 'Upload' },
  { id: 'details', label: 'Details' },
  { id: 'processing', label: 'Processing' },
  { id: 'review', label: 'Review' },
];

/**
 * The step of the import flow a job is in: uploading, choosing the exam, being read, or being
 * reviewed (also while adding and when done).
 */
export function importStep(job) {
  if (job.status === 'created' || job.status === 'uploading') return 'upload';
  if (job.status === 'uploaded') return 'details';
  if (job.status === 'processing' || job.status === 'failed' || job.status === 'cancelled') return 'processing';
  return 'review';
}

/** "12.5 of 480 MB" for the upload card. */
export function megabytesText(sent, total) {
  const mb = value => value / 2 ** 20;
  return `${mb(sent) < 10 ? mb(sent).toFixed(1) : Math.round(mb(sent))} of ${mb(total) < 10 ? mb(total).toFixed(1) : Math.round(mb(total))} MB`;
}
