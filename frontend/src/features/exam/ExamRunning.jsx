import { useState } from 'react';
import {
  formatClock,
  isScenario,
  reachableIndexes,
  remainingSeconds,
  stepBackTarget,
} from '../../domain/exam/examMode.js';
import { answeredCount, answerStates, isShown, responseOf, unansweredCount } from './examFlow.js';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import ExamQuestion from './ExamQuestion.jsx';
import { isUnseen } from '../../domain/study/studyRecord.js';
import Overview from './Overview.jsx';
import QuestionNav from './QuestionNav.jsx';
import ScenarioWarning from './ScenarioWarning.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import { pluralize } from '../../shared/lib/format.js';
import { useAuth } from '../../shared/session/auth.jsx';

const LOW_TIME_SECONDS = 300;

/** The exam while the clock runs: one question at a time, or the overview of all of them. */
export default function ExamRunning({ session, now, actions, studied, onLeave }) {
  const { show_number_exam: showNumber } = useAuth().user.preferences;
  const [confirming, setConfirming] = useState(null);
  const [leavesPage, setLeavesPage] = useState(false);
  const closeDialog = () => {
    setConfirming(null);
    setLeavesPage(false);
  };
  const remaining = remainingSeconds(session.deadline, now);
  const reachable = reachableIndexes(session.questions, session.locked, session.index, isShown(session));
  const clock = (
    <span className={`exam-clock ${remaining <= LOW_TIME_SECONDS ? 'is-low' : ''}`} role="timer" aria-label="Time left">
      {formatClock(remaining)}
    </span>
  );
  const open = unansweredCount(session);
  const states = answerStates(session);
  const dialog =
    confirming === 'finish' ? (
      <ConfirmDialog
        title="Finish the exam?"
        message={
          open
            ? `${pluralize(open, 'question', ['is', 'are'])} unanswered and will count as zero.`
            : 'Every question has an answer.'
        }
        confirmLabel="Finish exam"
        onConfirm={() => actions.finish('submitted')}
        onClose={() => setConfirming(null)}
      />
    ) : (
      confirming === 'abandon' && (
        <ConfirmDialog
          title="Leave this exam?"
          message="Leaving forfeits the exam: nothing is saved and you cannot continue it later."
          confirmLabel="Leave and forfeit"
          onConfirm={() => {
            actions.discard();
            if (leavesPage) onLeave();
          }}
          onClose={closeDialog}
        />
      )
    );

  const title = (
    <PageTitle
      onClose={() => {
        setLeavesPage(true);
        setConfirming('abandon');
      }}
    >
      Exam
    </PageTitle>
  );

  if (session.phase === 'overview') {
    return (
      <>
        {title}
        <div className="runner-controls exam-bar">
          <span>Overview</span>
          {clock}
        </div>
        <Overview
          questions={session.questions}
          states={states}
          reachable={reachable}
          onOpen={actions.openFromOverview}
          onBack={actions.backFromOverview}
          onFinish={() => setConfirming('finish')}
        />
        {dialog}
      </>
    );
  }

  const question = session.questions[session.index];
  const isLast = session.index === session.questions.length - 1;
  const stepBack = stepBackTarget(session.questions, session.index);
  const isWarningShown = isScenario(question) && !session.scenarioAcknowledged;
  return (
    <>
      {title}
      <div className="runner-controls exam-bar">
        <span>
          Question {session.index + 1} of {session.questions.length} · {answeredCount(session)} answered
        </span>
        {clock}
        <button type="button" className="button button-text" onClick={() => setConfirming('abandon')}>
          Abandon
        </button>
        <button type="button" className="button button-text" onClick={actions.openOverview}>
          Overview
        </button>
      </div>
      {isWarningShown && (
        <ScenarioWarning
          onContinue={() => actions.update({ scenarioAcknowledged: true })}
          onStepBack={stepBack >= 0 ? () => actions.goTo(stepBack) : undefined}
        />
      )}
      {!isWarningShown && (
        <>
          {isScenario(question) && (
            <p className="note" role="note">
              Scenario question: once you leave it you cannot come back to it.
            </p>
          )}
          <ExamQuestion
            key={question.number}
            question={question}
            response={responseOf(session, question)}
            onChange={next => actions.answer(question, next)}
            study={studied.forQuestion(question.number) ?? undefined}
            showNumber={showNumber}
            isUnseen={Boolean(studied.study) && isUnseen(studied.study, question.number)}
          />
        </>
      )}
      <div className="exam-actions exam-steps">
        <button
          type="button"
          className="button button-text"
          disabled={!reachable.has(session.index - 1)}
          onClick={() => actions.goTo(session.index - 1)}
        >
          Previous
        </button>
        {isLast ? (
          <button type="button" className="button button-primary" onClick={actions.openOverview}>
            <Icon name="check" />
            Finish exam
          </button>
        ) : (
          <button
            type="button"
            className="button button-primary"
            disabled={!reachable.has(session.index + 1)}
            onClick={() => actions.goTo(session.index + 1)}
          >
            Next
          </button>
        )}
      </div>
      <QuestionNav
        questions={session.questions}
        states={states}
        reachable={reachable}
        current={session.index}
        onGo={actions.goTo}
      />
      {dialog}
    </>
  );
}
