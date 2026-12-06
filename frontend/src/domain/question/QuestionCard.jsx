import { useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import HideQuestionDialog from './HideQuestionDialog.jsx';
import ContextPanel from './ContextPanel.jsx';
import FlagActions from './FlagActions.jsx';
import TagControl from '../study/TagControl.jsx';
import NoteControl from '../study/NoteControl.jsx';
import RichText from '../../shared/ui/RichText.jsx';
import { formatDate } from '../../shared/lib/format.js';
import { emptyResponse, gradeQuestion, isAnswered } from './grading.js';
import { optimistically } from '../../shared/lib/optimistic.js';
import { RENDERERS } from './renderers/renderers.js';
import { StatusChip } from './StatusChips.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import Tooltip from '../../shared/ui/Tooltip.jsx';

function provenance(question) {
  const parts = question.created_by ? [`added by ${question.created_by}`] : [];
  if (question.status === 'Verified' && question.verified_by) {
    parts.push(`verified by ${question.verified_by} on ${formatDate(question.verified_at)}`);
  }
  return parts.join(' · ');
}

export default function QuestionCard({
  question,
  isRevealedByDefault,
  isExplanationOpen = false,
  editUrl,
  returnTo,
  onDeleting,
  onDeleteFailed,
  onDeleted,
  onHide,
  onChecked,
  initialResponse,
  myFlags,
  onFlag,
  onRetireChange,
  study,
  note,
  onRevealChange,
  showNumber = false,
}) {
  const location = useLocation();
  const [response, setResponse] = useState(() => initialResponse ?? emptyResponse(question));
  const [isRevealed, setIsRevealed] = useState(isRevealedByDefault || initialResponse != null);
  const restoredResponse = useRef(initialResponse == null ? null : JSON.stringify(initialResponse));
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);
  const previousDefault = useRef(isRevealedByDefault);
  const Renderer = RENDERERS[question.type];
  const hasAnswer = isAnswered(question, response);
  const result = isRevealed && hasAnswer ? gradeQuestion(question, response) : null;
  const isSingleChoice = question.type === 'multiple_choice' && question.payload.answers.length === 1;
  const repair = question.flags.source_choice_repair;

  useEffect(() => {
    if (!result || !onChecked) return;
    if (restoredResponse.current === JSON.stringify(response)) return;
    restoredResponse.current = null;
    onChecked(question, result, response);
  }, [result?.correct, result?.total, JSON.stringify(response)]);

  useEffect(() => {
    if (previousDefault.current === isRevealedByDefault) return;
    previousDefault.current = isRevealedByDefault;
    setIsRevealed(isRevealedByDefault);
  }, [isRevealedByDefault]);

  useEffect(() => onRevealChange?.(isRevealed), [isRevealed]);

  function handleChange(next) {
    setResponse(next);
    if (isSingleChoice) setIsRevealed(true);
  }

  async function handleDelete() {
    await optimistically({
      apply: () => onDeleting?.(question),
      revert: () => onDeleteFailed?.(question),
      save: () => api.deleteQuestion(question.id, question.version),
    });
    onDeleted(question);
  }

  async function handleHide() {
    await onHide(question);
  }

  function reset() {
    setResponse(emptyResponse(question));
    setIsRevealed(false);
  }

  return (
    <article className="question-card" id={`question-${question.number}`}>
      <header className="question-header">
        {showNumber && <span className="question-number">{question.number}</span>}
        {question.area && (
          <span className="chip" title={question.area}>
            {question.area}
          </span>
        )}
        {question.retired && (
          <span className="chip chip-warning" title={question.retired_reason ?? undefined}>
            Retired
          </span>
        )}
        {question.status && <StatusChip status={question.status} />}
        {study && <TagControl study={study} />}
        <span className="question-header-end">
          {provenance(question) && <span className="provenance">{provenance(question)}</span>}
          <FlagActions question={question} myFlags={myFlags} onFlag={onFlag} onRetireChange={onRetireChange} />
          {editUrl && question.can_edit && (
            <Tooltip text="Change the text or answers of this question.">
              <Link
                to={editUrl}
                state={{ from: returnTo ?? location.pathname + location.search }}
                className="card-action"
              >
                <Icon name="edit" />
                Edit
              </Link>
            </Tooltip>
          )}
          {(onHide || (onDeleted && question.can_delete)) && (
            <Tooltip text={onHide ? 'Hide this question for yourself.' : 'Delete this question for everyone.'}>
              <button type="button" className="card-action is-danger" onClick={() => setIsConfirmingDelete(true)}>
                <Icon name={onHide ? 'eye-off' : 'trash'} />
                {onHide ? 'Hide' : 'Delete'}
              </button>
            </Tooltip>
          )}
        </span>
      </header>
      {question.retired && (
        <p className="note">
          This question is retired and not used in practice or exams
          {question.retired_reason ? `: ${question.retired_reason}` : '.'}
        </p>
      )}
      {question.panel && <ContextPanel panel={question.panel} />}
      {repair && (
        <p className="note">
          The source combined choices {repair.merged_label} and {repair.restored_label}; they are shown separately here.
        </p>
      )}
      <RichText markdown={question.stem} className="question-stem" />
      <Renderer question={question} response={response} onChange={handleChange} isRevealed={isRevealed} />
      <div className="question-actions">
        {isRevealed ? (
          <button type="button" className="button button-text" onClick={reset}>
            <Icon name="undo" />
            Try again
          </button>
        ) : (
          <>
            {question.type !== 'answer_reveal' && (
              <button
                type="button"
                className="button button-primary"
                disabled={!hasAnswer}
                onClick={() => setIsRevealed(true)}
              >
                <Icon name="check" />
                Check answer
              </button>
            )}
            <button type="button" className="button button-text" onClick={() => setIsRevealed(true)}>
              <Icon name="eye" />
              Show solution
            </button>
          </>
        )}
        {isRevealed && (note ?? study?.note) && <NoteControl note={note ?? study.note} number={question.number} />}
        {result && (
          <span className={`result ${result.correct === result.total ? 'is-correct' : 'is-wrong'}`} role="status">
            {result.correct === result.total ? '✓ Correct' : `✗ ${result.correct} of ${result.total} correct`}
          </span>
        )}
      </div>
      {isRevealed && (
        <details className="explanation" open={isExplanationOpen}>
          <summary>Explanation</summary>
          {question.flags.source_explanation_missing || !question.explanation ? (
            <p>No explanation was provided for this question.</p>
          ) : (
            <RichText markdown={question.explanation} />
          )}
        </details>
      )}
      {isConfirmingDelete && onHide && (
        <HideQuestionDialog
          question={question}
          canDelete={Boolean(onDeleted && question.can_delete)}
          onHide={handleHide}
          onDelete={handleDelete}
          onClose={() => setIsConfirmingDelete(false)}
        />
      )}
      {isConfirmingDelete && !onHide && (
        <ConfirmDialog
          title={`Delete question ${question.number}?`}
          message={`Question ${question.number} of ${question.exam_code ?? 'this exam'} moves to the trash and disappears for everyone, from practice, exams and PDFs. An admin can restore it from Deleted items.`}
          onConfirm={handleDelete}
          onClose={() => setIsConfirmingDelete(false)}
        />
      )}
    </article>
  );
}
