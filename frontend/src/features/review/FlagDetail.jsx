import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import { useAuth } from '../../shared/session/auth.jsx';
import useFetch from '../../shared/hooks/useFetch.js';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import Chip from '../../shared/ui/Chip.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import Status from '../../shared/ui/Status.jsx';
import QuestionCard from '../../domain/question/QuestionCard.jsx';
import { readOnlyQuestion } from '../../domain/question/readOnly.js';
import { OUTCOME_TONES, outcomeLabel } from '../../domain/question/flags.js';
import AppealCard from './AppealCard.jsx';
import FlagThread from './FlagThread.jsx';
import ReplyForm from './ReplyForm.jsx';
import { loadFailure } from './flagThread.js';

/** One flag: the whole question, the appeal and the conversation with the maintainers. */
export default function FlagDetail() {
  const { examSlug, flagId } = useParams();
  const navigate = useNavigate();
  const { refreshUser } = useAuth();
  const detail = useFetch(() => api.flag(examSlug, flagId), [examSlug, flagId]);
  const [update, setUpdate] = useState(null);
  const [isWithdrawing, setIsWithdrawing] = useState(false);
  useEffect(() => setUpdate(null), [detail.data]);
  // opening a flag as its owner marks it as seen, so the menu badge is read again
  useEffect(() => {
    if (detail.data) refreshUser();
  }, [detail.data]); // eslint-disable-line react-hooks/exhaustive-deps

  const data = detail.data;
  const flag = update ?? data?.flag;
  const isOwner = Boolean(data?.is_owner);
  // an answered flag can no longer be edited or replied to
  const isOpen = flag?.status === 'open';
  const canEdit = Boolean(data?.can_edit) && isOpen;
  const canReply = Boolean(data?.can_reply) && isOpen;
  const failure = detail.error && !data ? { ...detail.error, message: loadFailure(detail.error) } : null;

  return (
    <>
      <PageTitle to="/flags">{flag ? `Flag on question ${flag.number}` : 'Flag'}</PageTitle>
      <Link to="/flags" className="flag-back">
        Back to My flags
      </Link>
      <Status isLoading={detail.isLoading && !data} error={failure} />
      {flag && (
        <div className="flag-detail">
          <div className="flag-item-head">
            <Link to={`/${data.provider_slug}/${data.exam_slug}/questions`} className="exam-code">
              {data.exam_code}
            </Link>
            <Chip tone={OUTCOME_TONES[flag.status]}>{outcomeLabel(flag)}</Chip>
            {flag.username && !isOwner && <span className="hint">Flagged by {flag.username}</span>}
          </div>
          <div className="flag-layout">
            <div className="flag-main">
              <AppealCard flag={flag} examSlug={examSlug} canEdit={canEdit} onSaved={setUpdate} />
              <section className="exam-panel flag-conversation">
                <h2 className="panel-title">Conversation</h2>
                <FlagThread flag={flag} isOwner={isOwner} skipAppeal />
                {canReply && (
                  <ReplyForm
                    label={isOwner ? 'Write to the maintainers' : `Write to ${flag.username || 'the flagger'}`}
                    send={text => api.flagMessage(examSlug, flag.id, text)}
                    onSent={sent => setUpdate({ ...sent, username: sent.username ?? flag.username })}
                  />
                )}
              </section>
              {isOwner && (
                <div>
                  <button type="button" className="button button-text" onClick={() => setIsWithdrawing(true)}>
                    {isOpen ? 'Withdraw this flag' : 'Remove from my flags'}
                  </button>
                </div>
              )}
            </div>
            <section className="flag-question" aria-label="The question">
              <h2 className="panel-title">The question</h2>
              <QuestionCard question={readOnlyQuestion(data.question)} isRevealedByDefault isExplanationOpen />
            </section>
          </div>
        </div>
      )}
      {isWithdrawing && (
        <ConfirmDialog
          title={isOpen ? 'Withdraw this flag?' : 'Remove this flag?'}
          message={
            isOpen
              ? 'The flag and its conversation are deleted. This cannot be undone.'
              : 'The flag and its conversation are deleted from your list. The question and the decision stay as they are.'
          }
          confirmLabel={isOpen ? 'Withdraw' : 'Remove'}
          actionLabel={isOpen ? 'Withdrawing the flag' : 'Removing the flag'}
          successMessage={isOpen ? 'Flag withdrawn.' : 'Flag removed.'}
          onConfirm={async () => {
            await api.withdrawFlag(examSlug, flag.id);
            refreshUser();
            navigate('/flags');
          }}
          onClose={() => setIsWithdrawing(false)}
        />
      )}
    </>
  );
}
