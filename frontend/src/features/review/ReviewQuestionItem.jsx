import { useState } from 'react';
import { Link } from 'react-router-dom';
import { excerpt, verdictLabel, verdictTone } from '../../domain/check/checks.js';
import { StatusChip } from '../../domain/question/StatusChips.jsx';
import { typeLabel } from '../../domain/question/questionTypes.js';
import Chip from '../../shared/ui/Chip.jsx';
import HelpTip from '../../shared/ui/HelpTip.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import { headProblems, rowQuestion } from './browse.js';
import ReviewQuestionPanel from './ReviewQuestionPanel.jsx';
import { REVIEW_HELP } from './reviewHelp.js';

/**
 * One question of the Questions tab as a light row: text, chips and a quick Verify. A click opens the question
 * panel, which loads the whole question. `isPicked` is null for people who cannot select questions.
 */
export default function ReviewQuestionItem({
  result,
  isPicked = null,
  onPick,
  problemActions,
  onVerify,
  onUnverify,
  onRestored,
  onRetireChange,
  onDeleting,
  onDeleteFailed,
  onDeleted,
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [loads, setLoads] = useState(0);
  const question = rowQuestion(result);
  const { check } = result;
  const reloadAfter = handler => async question => {
    await handler(question);
    setLoads(count => count + 1);
  };
  const handlers = {
    onVerify: reloadAfter(onVerify),
    onUnverify: reloadAfter(onUnverify),
    onRestored,
    onRetireChange: reloadAfter(onRetireChange),
    onDeleting,
    onDeleteFailed,
    onDeleted,
  };

  return (
    <li className="review-row">
      {isPicked !== null && (
        <label className="review-pick">
          <input
            type="checkbox"
            aria-label={`Select question ${question.number} of ${question.exam_code}`}
            checked={isPicked}
            onChange={onPick}
          />
        </label>
      )}
      <div className="review-row-body">
        <button type="button" className="check-title" aria-haspopup="dialog" onClick={() => setIsOpen(true)}>
          <span className="check-excerpt">{excerpt(question.stem, 200) || `Question ${question.number}`}</span>
        </button>
        <div className="review-row-head">
          <Link to={`/${question.provider_slug}/${question.exam_slug}`} className="exam-code">
            {question.exam_code}
          </Link>
          <span className="chip">#{question.number}</span>
          <span className="chip">{typeLabel(question)}</span>
          {question.area && <span className="chip">{question.area}</span>}
          {question.retired && <Chip tone="warning">Retired</Chip>}
          {question.status && <StatusChip status={question.status} />}
          {headProblems(question.problems).map(problem => (
            <Chip key={problem.id} tone="danger">
              {problem.label}
            </Chip>
          ))}
          {check && <Chip tone={verdictTone(check.verdict)}>{verdictLabel(check.verdict)}</Chip>}
          {question.has_previous && (
            <>
              <Chip tone="warning">Changed by the verifier</Chip>
              <HelpTip label="Changed by the verifier">{REVIEW_HELP.changedByVerifier}</HelpTip>
            </>
          )}
          {question.can_verify && question.status !== 'Verified' && !question.retired && (
            <button type="button" className="button button-primary review-verify" onClick={() => onVerify(question)}>
              <Icon name="verify" />
              Verify
            </button>
          )}
          {question.can_verify && question.status === 'Verified' && !question.retired && (
            <button type="button" className="button button-text" onClick={() => onUnverify(question)}>
              <Icon name="undo" />
              Set to unverified
            </button>
          )}
        </div>
        {isOpen && (
          <ReviewQuestionPanel
            key={loads}
            row={question}
            check={check}
            canCheck={isPicked !== null}
            problemActions={problemActions}
            handlers={handlers}
            onClose={() => setIsOpen(false)}
          />
        )}
      </div>
    </li>
  );
}
