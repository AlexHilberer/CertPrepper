import QuestionCheck from '../../domain/check/QuestionCheck.jsx';
import CheckResult from '../../domain/check/CheckResult.jsx';
import QuestionCard from '../../domain/question/QuestionCard.jsx';
import QuestionPanel from '../../domain/question/QuestionPanel.jsx';
import QuestionWithSource from '../../domain/question/QuestionWithSource.jsx';
import { StatusChip } from '../../domain/question/StatusChips.jsx';
import { typeLabel } from '../../domain/question/questionTypes.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { api } from '../../shared/lib/api.js';
import Chip from '../../shared/ui/Chip.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import { editUrl } from './browse.js';
import ProblemList from './ProblemList.jsx';

function OpenProblems({ question, problemActions }) {
  const hasNoArea = question.problems.some(problem => problem.id === 'no_area' && !problem.accepted);
  const areas = useFetch(() => (hasNoArea ? api.examAreas(question.exam_slug) : Promise.resolve(null)), [hasNoArea]);
  return (
    <ProblemList
      question={question}
      areas={areas.data?.areas ?? []}
      isBusy={problemActions.isBusy}
      onSetArea={problemActions.setArea}
      onAccept={problemActions.accept}
    />
  );
}

function VerifyButton({ question, onVerify, onUnverify }) {
  const isVerified = question.status === 'Verified';
  return isVerified ? (
    <button type="button" className="button button-text" onClick={() => onUnverify(question)}>
      <Icon name="undo" />
      Set to unverified
    </button>
  ) : (
    <button type="button" className="button button-primary" onClick={() => onVerify(question)}>
      <Icon name="verify" />
      Verify
    </button>
  );
}

/**
 * The whole question of a Questions tab row, loaded when the panel opens: its problems, the check with Verify
 * or Set to unverified beside it, the source pages, the earlier version and the card's actions.
 * `canCheck` is true for people who may start checks.
 */
export default function ReviewQuestionPanel({ row, check, canCheck, problemActions, handlers, onClose }) {
  const { onVerify, onUnverify, onRestored, onRetireChange, onDeleting, onDeleteFailed, onDeleted } = handlers;
  return (
    <QuestionPanel
      title={`${row.exam_code} #${row.number}`}
      chips={
        <>
          <span className="chip">{typeLabel(row)}</span>
          {row.area && <span className="chip">{row.area}</span>}
          {row.retired && <Chip tone="warning">Retired</Chip>}
          {row.status && <StatusChip status={row.status} />}
        </>
      }
      load={() => api.question(row.id)}
      onClose={onClose}
    >
      {loaded => {
        const question = { ...row, ...loaded };
        const canVerify = question.can_verify && !question.retired;
        const verifyButton = canVerify && (
          <VerifyButton question={question} onVerify={onVerify} onUnverify={onUnverify} />
        );
        return (
          <>
            {question.problems.length > 0 && <OpenProblems question={question} problemActions={problemActions} />}
            {canCheck ? (
              <QuestionCheck questionId={question.id}>{verifyButton}</QuestionCheck>
            ) : (
              <>
                {verifyButton && <div className="review-bar">{verifyButton}</div>}
                {check && <CheckResult check={check} isStale={check.stale} />}
              </>
            )}
            <QuestionWithSource question={question} onRestored={onRestored}>
              <QuestionCard
                question={question}
                isRevealedByDefault
                isExplanationOpen
                editUrl={editUrl({ ...row, question })}
                onRetireChange={onRetireChange}
                onDeleting={onDeleting}
                onDeleteFailed={onDeleteFailed}
                onDeleted={onDeleted}
              />
            </QuestionWithSource>
          </>
        );
      }}
    </QuestionPanel>
  );
}
