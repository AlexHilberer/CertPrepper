import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import { formatDateTime, pluralize } from '../../shared/lib/format.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { preview } from '../../shared/lib/textPreview.js';
import Status from '../../shared/ui/Status.jsx';

const LIMIT = 200;

/**
 * Admin → Hidden: questions people hid for themselves, most hidden first. Many hides of one question usually
 * mean it is wrong, outdated or unclear.
 */
export default function HiddenQuestions() {
  const hidden = useFetch(() => api.hiddenQuestions({ limit: LIMIT }), []);
  const [exam, setExam] = useState('');
  const results = hidden.data?.results ?? [];
  const exams = useMemo(
    () =>
      [...new Map(results.map(item => [item.exam, item.exam_code])).entries()].sort((a, b) => a[1].localeCompare(b[1])),
    [results],
  );
  const rows = exam ? results.filter(item => item.exam === exam) : results;
  const most = Math.max(1, ...rows.map(item => item.count));

  return (
    <section className="exam-panel admin-card">
      <h2 className="panel-title">Hidden questions</h2>
      <p className="hint">
        Questions people removed for themselves only. The more people hide one, the more likely it has a problem: open
        it to check it, or flag and fix it.
      </p>
      <Status fetch={hidden} />
      {hidden.data && (
        <>
          <div className="hidden-toolbar">
            <label className="field">
              Exam
              <select value={exam} onChange={event => setExam(event.target.value)}>
                <option value="">All exams</option>
                {exams.map(([slug, code]) => (
                  <option key={slug} value={slug}>
                    {code}
                  </option>
                ))}
              </select>
            </label>
            <p className="hint" role="status">
              {pluralize(rows.length, 'question')}
              {hidden.data.count > results.length && ` (the ${results.length} most hidden of ${hidden.data.count})`}
            </p>
          </div>
          {rows.length === 0 && <p className="message">Nobody hid a question yet.</p>}
          <ul className="hidden-list">
            {rows.map(item => (
              <li key={item.id}>
                <div className="hidden-count" title={`${item.count} people`}>
                  <strong>{item.count}</strong>
                  <span className="hidden-bar" style={{ '--share': `${(item.count / most) * 100}%` }} />
                </div>
                <div className="hidden-body">
                  <div className="hidden-head">
                    <span className="exam-code">{item.exam_code}</span>
                    <Link to={`/${item.provider}/${item.exam}/questions/${item.id}/edit`}>Question {item.number}</Link>
                    <time className="hint" dateTime={item.last_at}>
                      last {formatDateTime(item.last_at)}
                    </time>
                  </div>
                  <p className="hidden-text">{preview(item.text, 160)}</p>
                  <details>
                    <summary>Hidden by {pluralize(item.count, 'person', undefined, 'people')}</summary>
                    <ul className="hidden-users">
                      {item.users.map(user => (
                        <li key={`${user.name}${user.at}`}>
                          {user.name} <span className="hint">{formatDateTime(user.at)}</span>
                        </li>
                      ))}
                    </ul>
                  </details>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
