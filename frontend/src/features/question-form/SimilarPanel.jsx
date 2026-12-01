import { pluralize } from '../../shared/lib/format.js';
import { useState } from 'react';
import { StatusChip } from '../../domain/question/StatusChips.jsx';
import { TYPE_LABELS } from '../../domain/question/questionTypes.js';
import { compareChoices, matchBand, matchLabel } from '../../domain/question/similarity.js';
import { preview } from '../../shared/lib/textPreview.js';
import QuestionCompare from '../../domain/question/QuestionCompare.jsx';
import Chip from '../../shared/ui/Chip.jsx';

const MESSAGES = {
  idle: 'Start typing the question text to check for similar questions.',
  checking: 'Checking for similar questions…',
  unavailable: 'Similarity check unavailable',
  disabled: 'Similar-question search is not set up.',
};

const matchTone = (score, thresholds) => (matchBand(score, thresholds) === 'strong' ? 'danger' : 'warning');

export function MatchCard({ match, thresholds, onView }) {
  const { question, score } = match;
  const area = question.area?.name ?? question.area;
  return (
    <li className="similar-card">
      <Chip tone={matchTone(score, thresholds)}>{matchLabel(score, thresholds)}</Chip>
      <p className="similar-stem">{preview(question.stem ?? '', 200)}</p>
      <div className="similar-chips">
        <span className="chip">#{question.number}</span>
        <span className="chip">{TYPE_LABELS[question.type] ?? question.type}</span>
        {area && <span className="chip">{area}</span>}
        {question.status && <StatusChip status={question.status} />}
        {question.retired && <Chip tone="warning">Retired</Chip>}
        <button type="button" className="button button-text similar-view" onClick={() => onView(match)}>
          View
        </button>
      </div>
    </li>
  );
}

/**
 * The draft and one of its closest existing questions side by side, like a diff; a picker chooses
 * among the three best.
 */
export default function SimilarPanel({ similar, examCode, draft }) {
  const [selectedId, setSelectedId] = useState(null);
  const { status, results, thresholds, reason } = similar;
  const { top, selected } = compareChoices(results, selectedId);
  const hasResults = top.length > 0 && (status === 'ready' || status === 'checking');
  const summary =
    status === 'ready'
      ? results.length
        ? `similar ${pluralize(results.length, 'question')} found` +
          (results.length > top.length ? `, the ${top.length} closest shown` : '')
        : 'No similar questions found.'
      : status === 'unavailable' && reason
        ? reason
        : MESSAGES[status];
  return (
    <div className="similar-panel">
      <div aria-live="polite">
        <p className={`similar-summary ${hasResults ? 'is-warning' : ''}`}>{summary}</p>
        {status === 'checking' && results.length > 0 && (
          <p className="hint">Showing the last results until the check finishes.</p>
        )}
      </div>
      {hasResults && (
        <>
          <div className="compare-picker" role="group" aria-label="Closest questions">
            {top.map(match => (
              <button
                key={match.question.id}
                type="button"
                className={`compare-pick ${match === selected ? 'is-active' : ''}`}
                aria-pressed={match === selected}
                onClick={() => setSelectedId(match.question.id)}
              >
                <span>#{match.question.number}</span>
                <Chip tone={matchTone(match.score, thresholds)}>{matchLabel(match.score, thresholds)}</Chip>
              </button>
            ))}
          </div>
          <QuestionCompare
            key={`${draft.type}:${selected.question.id}`}
            before={draft}
            after={selected.question}
            beforeTitle="Your draft"
            afterTitle={`${examCode} #${selected.question.number} · ${selected.question.status}${selected.question.retired ? ' · Retired' : ''}`}
            afterLabel={`Existing question ${selected.question.number}`}
          />
        </>
      )}
    </div>
  );
}
