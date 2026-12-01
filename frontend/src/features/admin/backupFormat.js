import { pluralize } from '../../shared/lib/format.js';
const UNITS = ['KB', 'MB', 'GB', 'TB'];

/** A byte count as "812 KB", "4.2 MB" or "1.3 GB". */
export function sizeLabel(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '';
  if (bytes < 1000) return `${bytes} B`;
  let value = bytes;
  let unit = -1;
  while (value >= 1000 && unit < UNITS.length - 1) {
    value /= 1000;
    unit += 1;
  }
  return `${value >= 100 ? Math.round(value) : value.toFixed(1)} ${UNITS[unit]}`;
}

/** The UTC time in a stamp such as `20261117T131800Z` as "2026-11-17 13:18 UTC"; other text is returned as is. */
export function stampLabel(stamp) {
  const match = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})\d{2}Z$/.exec(stamp);
  return match ? `${match[1]}-${match[2]}-${match[3]} ${match[4]}:${match[5]} UTC` : stamp;
}

/** "just now", "5 minutes ago", "3 hours ago" or "2 days ago" for a date-time text. */
export function ageLabel(isoText, now = Date.now()) {
  const minutes = Math.floor((now - new Date(isoText).getTime()) / 60000);
  if (Number.isNaN(minutes)) return '';
  if (minutes < 1) return 'just now';
  const [count, noun] =
    minutes < 60
      ? [minutes, 'minute']
      : minutes < 1440
        ? [Math.floor(minutes / 60), 'hour']
        : [Math.floor(minutes / 1440), 'day'];
  return `${pluralize(count, noun)} ago`;
}

/** What the backup request is doing: `{ text, tone, isActive }`, or null when there is nothing to say. */
export function requestStatus(request) {
  if (!request) return null;
  if (request.status === 'queued')
    return { text: 'Waiting for the backup job to start…', tone: 'primary', isActive: true };
  if (request.status === 'running') return { text: 'Backing up…', tone: 'primary', isActive: true };
  if (request.status === 'failed')
    return { text: request.error || 'The backup failed.', tone: 'danger', isActive: false };
  if (request.status === 'done')
    return request.archive_missing
      ? { text: 'That backup was deleted', tone: 'warning', isActive: false }
      : { text: `Backup ${stampLabel(request.stamp)} finished`, tone: 'success', isActive: false };
  return null;
}
