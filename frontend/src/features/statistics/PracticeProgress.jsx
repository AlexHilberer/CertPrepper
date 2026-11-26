import { useState } from 'react';
import { analytics } from '../../shared/lib/usageEvents.js';
import { api } from '../../shared/lib/api.js';
import { describeProgress } from '../../domain/study/practiceProgress.js';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import StackedBar from '../../shared/ui/StackedBar.jsx';
import SectionTitle from './SectionTitle.jsx';

/** How far the person is through the practice list (checked and correct), with a reset; `progress` is a useFetch result. */
export default function PracticeProgress({ examSlug, progress }) {
  const [isConfirming, setIsConfirming] = useState(false);
  const data = progress.data;
  if (!data) return null;
  const { percentDone, percentCorrect } = describeProgress(data);
  return (
    <section className="exam-panel" aria-label="Practice progress">
      <div className="catalog-head">
        <SectionTitle icon="book">Practice progress</SectionTitle>
        {data.answered > 0 && (
          <button type="button" className="button button-text" onClick={() => setIsConfirming(true)}>
            <Icon name="undo" />
            Reset progress
          </button>
        )}
      </div>
      {!data.enabled && <p className="hint">Remembering practice is turned off in Settings.</p>}
      {data.answered === 0 ? (
        <p className="hint">No question checked in practice yet.</p>
      ) : (
        <>
          <p>
            {data.answered} of {data.total} questions checked ({percentDone}%), {percentCorrect}% of them correct.
          </p>
          <StackedBar
            label="Practice progress"
            total={data.total}
            segments={[
              { value: data.correct, tone: 'success', label: 'correct' },
              { value: data.answered - data.correct, tone: 'danger', label: 'wrong or partly right' },
            ]}
          />
        </>
      )}
      {isConfirming && (
        <ConfirmDialog
          title="Reset your practice progress?"
          message="The checked questions and your saved answers in practice are deleted, so the list starts at question 1 again. Your memory boxes, tags and marks stay. This cannot be undone."
          confirmLabel="Reset progress"
          onConfirm={async () => {
            await api.resetProgress(examSlug);
            analytics.trackEvent('progress_reset');
            progress.reload();
          }}
          onClose={() => setIsConfirming(false)}
        />
      )}
    </section>
  );
}
