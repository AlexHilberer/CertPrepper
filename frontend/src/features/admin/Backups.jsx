import { useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { formatDateTime, formatNumber } from '../../shared/lib/format.js';
import useFetch from '../../shared/hooks/useFetch.js';
import usePollWhile from '../../shared/hooks/usePollWhile.js';
import Chip from '../../shared/ui/Chip.jsx';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import HelpTip from '../../shared/ui/HelpTip.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import Status from '../../shared/ui/Status.jsx';
import { ADMIN_HELP } from './adminHelp.js';
import { ageLabel, requestStatus, sizeLabel, stampLabel } from './backupFormat.js';

const POLL_MS = 5000;
const TIER_TONES = { Hot: 'primary' };
const ARCHIVE_TITLE =
  'This archive is in the Archive tier and must be rehydrated in Azure before it can be downloaded.';

function Row({ backup, isNewest, onDelete }) {
  const isArchived = backup.tier === 'Archive';
  return (
    <tr>
      <td title={ageLabel(backup.created_at)}>
        <strong>{formatDateTime(backup.created_at)}</strong>{' '}
        {isNewest && (
          <Chip tone="success" title="A redeploy restores this one">
            Newest
          </Chip>
        )}
      </td>
      <td className="number">{sizeLabel(backup.size)}</td>
      <td className="number" data-label="Rows">
        {formatNumber(backup.rows)}
      </td>
      <td className="number" data-label="Pictures">
        {formatNumber(backup.images)}
      </td>
      <td>
        <Chip tone={TIER_TONES[backup.tier]} title={isArchived ? ARCHIVE_TITLE : undefined}>
          {backup.tier}
        </Chip>
      </td>
      <td className="catalog-actions">
        {!isArchived && (
          <a className="card-action" href={api.backupDownloadUrl(backup.stamp)} download>
            <Icon name="download" />
            Download
          </a>
        )}
        <button type="button" className="card-action is-danger" onClick={() => onDelete(backup)}>
          <Icon name="trash" />
          Delete
        </button>
      </td>
    </tr>
  );
}

function BackupTable({ backups, onDelete }) {
  return (
    <table className="data-table backup-table" aria-label="Backups">
      <thead>
        <tr>
          <th>Made</th>
          <th className="number">Size</th>
          <th className="number">Rows</th>
          <th className="number">Pictures</th>
          <th>Tier</th>
          <th />
        </tr>
      </thead>
      <tbody>
        {backups.map((backup, index) => (
          <Row key={backup.stamp} backup={backup} isNewest={index === 0} onDelete={onDelete} />
        ))}
      </tbody>
    </table>
  );
}

export default function Backups() {
  const list = useFetch(api.adminBackups, []);
  const [isConfirmingStart, setIsConfirmingStart] = useState(false);
  const [deleting, setDeleting] = useState(null);
  const [deleted, setDeleted] = useState([]);
  const data = list.data && { ...list.data, backups: list.data.backups.filter(item => !deleted.includes(item.stamp)) };
  const status = requestStatus(data?.request);
  const isActive = Boolean(status?.isActive);
  usePollWhile(isActive, async () => list.reload(), POLL_MS);

  return (
    <section className="exam-panel admin-card">
      <div className="catalog-head">
        <h2 className="panel-title with-tip">
          Backups
          <HelpTip label="backups">{ADMIN_HELP.backups}</HelpTip>
        </h2>
        <button
          type="button"
          className="button button-primary"
          disabled={isActive || !data}
          title={isActive ? 'A backup is already queued or running.' : undefined}
          onClick={() => setIsConfirmingStart(true)}
        >
          Back up now
        </button>
      </div>
      <p className="hint">
        A backup is one archive file of the whole question bank and its pictures.
        {data && ` One is made ${data.schedule}, stored in ${data.target}.`} A redeploy restores the newest one unless
        told otherwise.
      </p>
      {status && (
        <p
          className={`message backup-status ${status.tone === 'danger' ? 'message-error' : ''}`}
          role={status.tone === 'danger' ? 'alert' : 'status'}
        >
          {status.isActive && <span className="spinner banner-spinner" aria-hidden="true" />}
          {status.text}
        </p>
      )}
      {data?.error && (
        <p className="message message-error" role="alert">
          {data.error}
        </p>
      )}
      <Status fetch={list} />
      {data && data.backups.length === 0 && !data.error && (
        <p className="message">No backup yet. Back up now to create the first one.</p>
      )}
      {data && data.backups.length > 0 && <BackupTable backups={data.backups} onDelete={setDeleting} />}
      {isConfirmingStart && (
        <ConfirmDialog
          title="Back up now?"
          message="This queues a full backup of the current question bank and its pictures. It takes about a minute."
          confirmLabel="Back up now"
          onConfirm={async () => {
            await api.startBackup();
            list.reload();
          }}
          onClose={() => setIsConfirmingStart(false)}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title="Delete this backup?"
          message={`Delete backup ${stampLabel(deleting.stamp).replace(' UTC', '')}? This cannot be undone; it only removes this archive.`}
          onConfirm={async () => {
            try {
              await api.deleteBackup(deleting.stamp);
            } catch (error) {
              if (error.status !== 404) throw error;
            }
            setDeleted(previous => [...previous, deleting.stamp]);
            list.reload();
          }}
          onClose={() => setDeleting(null)}
        />
      )}
    </section>
  );
}
