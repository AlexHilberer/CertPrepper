import { Link } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import Status from '../../shared/ui/Status.jsx';
import { formatNumber, percentOf } from '../../shared/lib/format.js';
import useFetch from '../../shared/hooks/useFetch.js';
import ActivityChart from './ActivityChart.jsx';

function Leaders({ title, rows, unit }) {
  return (
    <section className="exam-panel admin-card">
      <h2 className="panel-title">{title}</h2>
      {rows.length === 0 ? (
        <p className="hint">Nobody yet.</p>
      ) : (
        <ol className="leader-list">
          {rows.map(row => (
            <li key={row.username}>
              <span>{row.name}</span>
              <span className="leader-count">
                {formatNumber(row.count)} {unit}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export default function Overview({ version }) {
  const stats = useFetch(api.stats, [version]);
  const data = stats.data;
  const verifiedShare = percentOf(data?.questions.verified, data?.questions.total);

  return (
    <>
      <Status isLoading={stats.isLoading && !data} error={stats.error} />
      {data && (
        <>
          <section className="kpi-grid" aria-label="Totals">
            <div className="exam-panel kpi">
              <span className="kpi-label">Registered users</span>
              <strong>{formatNumber(data.users.total)}</strong>
            </div>
            <div className="exam-panel kpi">
              <span className="kpi-label">Questions</span>
              <strong>{formatNumber(data.questions.total)}</strong>
              <span className="kpi-detail">{formatNumber(data.questions.submitted)} added by users</span>
            </div>
            <div className="exam-panel kpi">
              <span className="kpi-label">Verified</span>
              <strong>{verifiedShare}%</strong>
              <span className="kpi-detail">{formatNumber(data.questions.verified)} questions</span>
            </div>
            <Link to="/review" className="exam-panel kpi">
              <span className="kpi-label">Waiting for review</span>
              <strong>{formatNumber(data.questions.unverified)}</strong>
              <span className="kpi-detail">in {data.review_queue.length} exams</span>
            </Link>
          </section>

          <section className="exam-panel admin-card">
            <h2 className="panel-title">Activity, last 12 weeks</h2>
            <ActivityChart weeks={data.activity} />
          </section>

          <div className="admin-grid">
            <Leaders title="Top contributors" rows={data.top_contributors} unit="added" />
            <Leaders title="Top reviewers" rows={data.top_reviewers} unit="verified" />
          </div>

          <div className="admin-grid">
            <section className="exam-panel admin-card">
              <h2 className="panel-title">Review queue</h2>
              {data.review_queue.length === 0 ? (
                <p className="hint">Nothing to review.</p>
              ) : (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Exam</th>
                      <th className="number">Unverified</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.review_queue.map(row => (
                      <tr key={row.exam}>
                        <td>
                          <Link to={`/review?exam=${row.exam}`} className="exam-code">
                            {row.code}
                          </Link>{' '}
                          <span className="hint capitalize">{row.provider}</span>
                        </td>
                        <td className="number">{formatNumber(row.count)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
            <section className="exam-panel admin-card">
              <h2 className="panel-title">Providers</h2>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Provider</th>
                    <th className="number">Exams</th>
                    <th className="number">Questions</th>
                  </tr>
                </thead>
                <tbody>
                  {data.providers.map(row => (
                    <tr key={row.slug}>
                      <td>
                        <Link to={`/${row.slug}`}>{row.name}</Link>
                      </td>
                      <td className="number">{row.exams}</td>
                      <td className="number">{formatNumber(row.questions)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>
        </>
      )}
    </>
  );
}
