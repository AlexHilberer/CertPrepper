import { useEffect, useState } from 'react';
import { api } from '../../shared/lib/api.js';
import useAction from '../../shared/hooks/useAction.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { useAuth } from '../../shared/session/auth.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import CheckResult from './CheckResult.jsx';
import usePollWhile from '../../shared/hooks/usePollWhile.js';
import { isNewCheck, MAX_QUESTION_POLLS, QUESTION_POLL_MS } from './checks.js';

/**
 * The Check action of one question and, once there is one, its verdict; nothing for a provider without a source.
 * `children` are more buttons for the bar beside Check, which then shows even without a source.
 */
export default function QuestionCheck({ questionId, children = null }) {
  const { user } = useAuth();
  const loaded = useFetch(() => api.questionCheck(questionId), [questionId]);
  const [live, setLive] = useState(null);
  const [wait, setWait] = useState(null);
  useEffect(() => setLive(null), [loaded.data]);
  const current = live ?? loaded.data;

  const queue = useAction({ label: 'Queuing the check', success: 'Check queued.' }, async () => {
    await api.checkQuestion(questionId);
    setWait({ before: current?.check ?? null, polls: 0 });
  });
  usePollWhile(
    wait !== null,
    async () => {
      const next = await api.questionCheck(questionId);
      const isDone = isNewCheck(wait.before, next.check);
      if (isDone) {
        setLive(next);
        api.forgetReads();
      }
      setWait(isDone || wait.polls + 1 >= MAX_QUESTION_POLLS ? null : { ...wait, polls: wait.polls + 1 });
    },
    QUESTION_POLL_MS,
  );

  const canCheck = Boolean(current?.checkable);
  if (!canCheck && !children) return null;
  return (
    <div className="question-check">
      {((user.is_admin && canCheck) || children) && (
        <div className="review-bar">
          {user.is_admin && canCheck && (
            <button
              type="button"
              className="button"
              onClick={queue.run}
              disabled={queue.isBusy || wait !== null}
              aria-busy={wait !== null}
            >
              <Icon name="refresh" />
              {wait !== null ? 'Checking…' : current.check ? 'Check again' : 'Check'}
            </button>
          )}
          {children}
        </div>
      )}
      {canCheck && current.check && <CheckResult check={current.check} isStale={current.check.stale} />}
    </div>
  );
}
