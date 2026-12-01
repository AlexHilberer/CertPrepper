import HelpTip from '../../shared/ui/HelpTip.jsx';
import { ADMIN_HELP } from './adminHelp.js';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ACTIVITY_KINDS, DEFAULT_ACTIVITY_KINDS, PAGE, groupByDay, toggleKind } from './activityKinds.js';
import { api } from '../../shared/lib/api.js';
import Status from '../../shared/ui/Status.jsx';
import { formatDate, pluralize } from '../../shared/lib/format.js';
import Icon from '../../shared/ui/Icon.jsx';
import useFetch from '../../shared/hooks/useFetch.js';
import useIsStale from '../../shared/hooks/useIsStale.js';

const KINDS = Object.fromEntries(ACTIVITY_KINDS.map(kind => [kind.id, kind]));
const timeOf = when => new Date(when).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

/**
 * Admin → Activity: what people added, verified, imported and flagged, newest first; every entry
 * opens the page where it can be handled.
 */
export default function ActivityLog() {
  const [kinds, setKinds] = useState(DEFAULT_ACTIVITY_KINDS);
  const [limit, setLimit] = useState(PAGE);
  const log = useFetch(() => api.activity({ kinds, limit }), [kinds.join(','), limit]);
  const change = next => {
    setKinds(next);
    setLimit(PAGE);
  };
  const isSwitching = useIsStale(log.data, kinds.join(','));
  const data = isSwitching ? null : log.data;
  const entries = data?.results ?? [];

  return (
    <section className="exam-panel admin-card">
      <h2 className="panel-title with-tip">
        Activity
        <HelpTip label="the activity filters">{ADMIN_HELP.activity}</HelpTip>
      </h2>
      <p className="hint">Who added, verified, imported and flagged what. Open an entry to look at it.</p>
      <fieldset className="activity-filters">
        <legend>Show</legend>
        <div className="activity-chips">
          {ACTIVITY_KINDS.map(kind => (
            <label key={kind.id} className="activity-chip">
              <input
                type="checkbox"
                checked={kinds.includes(kind.id)}
                onChange={() => change(toggleKind(kinds, kind.id))}
              />
              <Icon name={kind.icon} />
              <span>{kind.label}</span>
            </label>
          ))}
        </div>
        <div className="activity-filter-actions">
          <button
            type="button"
            className="button button-text"
            disabled={kinds.length === ACTIVITY_KINDS.length}
            onClick={() => change(ACTIVITY_KINDS.map(kind => kind.id))}
          >
            Select all
          </button>
          <button
            type="button"
            className="button button-text"
            disabled={kinds.join(',') === DEFAULT_ACTIVITY_KINDS.join(',')}
            onClick={() => change(DEFAULT_ACTIVITY_KINDS)}
          >
            Reset
          </button>
        </div>
      </fieldset>
      <p className="hint" role="status">
        {data ? pluralize(data.count, 'entry', undefined, 'entries') : ''}
      </p>
      <Status isLoading={(log.isLoading && !log.data) || isSwitching} error={log.error} />
      {data && entries.length === 0 && <p className="message">Nothing happened yet.</p>}
      {groupByDay(entries, formatDate).map(({ day, entries: dayEntries }) => (
        <section key={day} className="activity-day" aria-label={day}>
          <h3 className="activity-day-title">{day}</h3>
          <ul className="activity-list">
            {dayEntries.map(entry => (
              <li key={entry.id}>
                <span className={`activity-icon activity-icon-${entry.kind}`} title={KINDS[entry.kind]?.label}>
                  <Icon name={KINDS[entry.kind]?.icon ?? 'chart'} />
                </span>
                <div className="activity-body">
                  <Link to={entry.link}>{entry.text}</Link>
                  <span className="activity-meta">
                    <time dateTime={entry.when}>{timeOf(entry.when)}</time>
                    {entry.exam_code && <span className="exam-code">{entry.exam_code}</span>}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {data && data.count > entries.length && (
        <div>
          <button type="button" className="button button-text" onClick={() => setLimit(limit + PAGE)}>
            Show more ({data.count - entries.length} older)
          </button>
        </div>
      )}
    </section>
  );
}
