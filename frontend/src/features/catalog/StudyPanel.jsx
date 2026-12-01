import { pluralize } from '../../shared/lib/format.js';
import { analytics } from '../../shared/lib/usageEvents.js';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import Chip from '../../shared/ui/Chip.jsx';
import StackedBar from '../../shared/ui/StackedBar.jsx';
import AttemptHistory from '../../domain/exam/AttemptHistory.jsx';
import { averagePercent } from '../../domain/exam/attemptStats.js';
import useAttempts from '../../domain/exam/useAttempts.js';
import useStudy from '../../domain/study/useStudy.js';
import Status from '../../shared/ui/Status.jsx';
import { loadSession } from '../../domain/exam/examSession.js';
import { memoryShares, modeUrl } from './studyPanel.js';
import { continueUrl } from './progress.js';
import { describeProgress } from '../../domain/study/practiceProgress.js';

const SHARE_LABELS = { good: 'Good', medium: 'Medium', poor: 'Poor' };
const SHARE_TONES = { good: 'success', medium: 'warning', poor: 'danger' };

const MODES = [
  { mode: 'practice', label: 'Practice' },
  { mode: 'cards', label: 'Index cards' },
  { mode: 'exam', label: 'Exam' },
];

function ModeTile({ icon, title, text, to, action, secondary, children }) {
  return (
    <div className="study-tile">
      <h3>
        <Icon name={icon} />
        {title}
      </h3>
      <p className="study-tile-text">{text}</p>
      <div className="study-tile-stats">{children}</div>
      <div className="study-tile-actions">
        <Link to={to} className="button button-primary">
          <Icon name="arrow-right" />
          {action}
        </Link>
        {secondary}
      </div>
    </div>
  );
}

/**
 * The way into the three study modes of an exam. What narrows the questions (tags, difficult, memory) is chosen
 * when a mode starts, and the numbers about the person's results are on the statistics page.
 */
export default function StudyPanel({ exam, providerSlug, user, progress }) {
  const [isConfirming, setIsConfirming] = useState(false);
  const examUrl = `/${providerSlug}/${exam.slug}`;
  const data = progress.data;
  const isTracked = Boolean(data?.enabled);
  const hasProgress = isTracked && data.answered > 0;
  const verified = exam.status_counts.Verified;
  const attempts = useAttempts(exam.slug);
  const average = averagePercent(attempts.data);
  const { study, error: studyError } = useStudy(exam.slug);
  const isCardsTracked = Boolean(study?.tracking.cards);
  const shares = study ? memoryShares(study.boxes, verified) : [];
  const hasMemory = isCardsTracked && shares.some(share => share.count > 0);
  const { percentCorrect } = data ? describeProgress(data) : { percentCorrect: 0 };
  const isWaiting = (!data && !progress.error) || (!study && !studyError) || (!attempts.data && !attempts.error);

  if (isWaiting) return <Status isLoading error={null} />;
  return (
    <section className="exam-panel study-panel" aria-label="Study">
      <h2 className="panel-title">Study</h2>
      <div className="study-tiles">
        <ModeTile
          icon="book"
          title="Practice"
          text={
            isTracked
              ? `${data.answered} of ${data.total} questions checked`
              : 'Work through the questions at your own pace, with solutions on request.'
          }
          to={
            hasProgress
              ? continueUrl(`${examUrl}/questions`, data, user.preferences.random_practice)
              : modeUrl(examUrl, 'practice')
          }
          action={hasProgress ? 'Continue practicing' : 'Start practicing'}
          secondary={
            hasProgress && (
              <button
                type="button"
                className="button button-text study-reset"
                title="Delete your progress in this exam"
                onClick={() => setIsConfirming(true)}
              >
                <Icon name="undo" />
                Reset
              </button>
            )
          }
        >
          {isTracked && (
            <StackedBar
              label="Practice progress"
              total={data.total}
              segments={[
                { value: data.correct, tone: 'success', label: 'correct' },
                { value: data.answered - data.correct, tone: 'danger', label: 'wrong or partly right' },
              ]}
            />
          )}
          {hasProgress && (
            <div className="study-badges">
              <Chip tone="success">{percentCorrect}% correct</Chip>
            </div>
          )}
        </ModeTile>
        {verified > 0 && (
          <ModeTile
            icon="cards"
            title="Index cards"
            text={
              hasMemory
                ? 'How well you know the questions'
                : 'One question at a time. The ones you know less well come back more often.'
            }
            to={modeUrl(examUrl, 'cards')}
            action="Start cards"
          >
            {hasMemory && (
              <div className="study-badges">
                {shares.map(share => (
                  <Chip key={share.key} tone={SHARE_TONES[share.key]}>
                    {SHARE_LABELS[share.key]} {share.percent}%
                  </Chip>
                ))}
              </div>
            )}
          </ModeTile>
        )}
        {verified > 0 && (
          <ModeTile
            icon="clock"
            title="Exam"
            text={
              average === null
                ? 'A timed mock exam with a pass mark. You see the solutions at the end.'
                : `Average score over ${pluralize(attempts.data.length, 'exam')}`
            }
            to={modeUrl(examUrl, 'exam')}
            action={loadSession(user.id, exam.slug) ? 'Resume exam' : 'Start exam'}
          >
            {average !== null && (
              <>
                <StackedBar
                  label="Average exam score"
                  total={100}
                  segments={[
                    { value: average, tone: 'success', label: 'points won' },
                    { value: 100 - average, tone: 'danger', label: 'points missed' },
                  ]}
                />
                <div className="study-badges">
                  <Chip tone="success">{average}% average</Chip>
                </div>
              </>
            )}
            <AttemptHistory examSlug={exam.slug} attempts={attempts} showLast={false} />
          </ModeTile>
        )}
      </div>
      <Status fetch={progress} />
      <div className="study-footer">
        <Link to={`${examUrl}/statistics`} className="button button-text">
          <Icon name="chart" />
          Statistics and tags
        </Link>
      </div>
      {isConfirming && (
        <ConfirmDialog
          title="Reset your progress?"
          message="Your progress in this exam is deleted. This cannot be undone."
          confirmLabel="Reset progress"
          onConfirm={async () => {
            await api.resetProgress(exam.slug);
            analytics.trackEvent('progress_reset');
            progress.reload();
          }}
          onClose={() => setIsConfirming(false)}
        />
      )}
    </section>
  );
}
