import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import Chip from '../../shared/ui/Chip.jsx';
import DeleteImportDialog from './DeleteImportDialog.jsx';
import ImportDetails from './ImportDetails.jsx';
import ImportReview from './ImportReview.jsx';
import TaskProgress from './TaskProgress.jsx';
import ImportSteps from './ImportSteps.jsx';
import Status from '../../shared/ui/Status.jsx';
import useAction from '../../shared/hooks/useAction.js';
import useFetch from '../../shared/hooks/useFetch.js';
import usePollWhile from '../../shared/hooks/usePollWhile.js';
import ErrorNote from '../../shared/ui/ErrorNote.jsx';
import { examLabel, isBudgetPause, isRunning, progressText, STATUS_LABELS, STATUS_TONES } from './importStatus.js';
import Icon from '../../shared/ui/Icon.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';

const POLL_MS = 3000;

export default function ImportJob() {
  const { jobId } = useParams();
  const navigate = useNavigate();
  const job = useFetch(() => api.importJob(jobId), [jobId]);
  const [isDeleting, setIsDeleting] = useState(false);
  const data = job.data;
  const retry = useAction(
    { label: 'Trying again', success: 'Trying again. It carries on in the background.' },
    async () => {
      await api.retryImport(jobId);
      job.reload();
    },
  );

  usePollWhile(Boolean(data) && isRunning(data), job.reload, POLL_MS);

  const isReviewing = data?.status === 'review' || data?.status === 'done';

  return (
    <div className={`import-column ${isReviewing ? 'is-wide' : ''}`}>
      <p className="breadcrumbs">
        <Link to="/import">Imports</Link>
      </p>
      <PageTitle to="/import">{data?.filename || 'Import'}</PageTitle>
      <Status fetch={job} />
      {data && (
        <>
          <div className="import-meta">
            <Chip tone={STATUS_TONES[data.status]}>{STATUS_LABELS[data.status] ?? data.status}</Chip>
            <span className="hint">
              {examLabel(data, { withProvider: true })}
              {data.user ? ` · ${data.user}` : ''}
            </span>
          </div>
          <ImportSteps job={data} />
          {data.warnings?.length > 0 && (
            <ul className="notice import-warnings" role="status">
              {data.warnings.map(warning => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
          {data.status === 'uploaded' && <ImportDetails job={data} onStarted={job.reload} />}
          {isRunning(data) && data.status !== 'review' && (
            <div className="card import-progress">
              <TaskProgress
                title={progressText(data)}
                done={data.progress?.done ?? 0}
                total={data.progress?.total ?? 0}
                note="You can leave this page. This carries on in the background and stays in your list of imports."
              />
            </div>
          )}
          {data.status === 'uploading' && (
            <p className="message" role="status">
              The upload was interrupted. Delete this import and upload the file again.
            </p>
          )}
          {data.status === 'failed' && (
            <>
              {isBudgetPause(data) ? (
                <p className="notice" role="status">
                  {data.error} It carries on by itself, nothing has to be done.
                </p>
              ) : (
                <p className="message message-error" role="alert">
                  {data.error || 'The import failed.'}
                </p>
              )}
              <div className="form-actions">
                <button type="button" className="button" disabled={retry.isBusy} onClick={retry.run}>
                  <Icon name="refresh" />
                  Try again
                </button>
              </div>
              <ErrorNote error={retry.error} />
            </>
          )}
          {(data.status === 'review' || data.status === 'done') && (
            <ImportReview job={data} reloadJob={job.reload} onDelete={() => setIsDeleting(true)} />
          )}
          {data.status !== 'review' && data.status !== 'done' && (
            <div className="form-actions is-start">
              <button type="button" className="button button-text" onClick={() => setIsDeleting(true)}>
                <Icon name="trash" />
                Delete this import
              </button>
            </div>
          )}
        </>
      )}
      {isDeleting && (
        <DeleteImportDialog jobId={jobId} onDeleted={() => navigate('/import')} onClose={() => setIsDeleting(false)} />
      )}
    </div>
  );
}
