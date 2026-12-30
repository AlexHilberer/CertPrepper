import { api } from '../../shared/lib/api.js';
import { formatDateTime } from '../../shared/lib/format.js';
import useFetch from '../../shared/hooks/useFetch.js';
import Status from '../../shared/ui/Status.jsx';
import { answerTotal, goodShare, monthLabel, trimmedMonths } from './analysisMonths.js';

const MODES = [
  { key: 'practice', label: 'Practice' },
  { key: 'exam', label: 'Exam' },
  { key: 'cards', label: 'Cards' },
];

function ModeCell({ counts }) {
  const total = answerTotal(counts);
  if (total === 0) return <td className="number cell-note">–</td>;
  return (
    <td className="number" title={`${counts[0]} good, ${counts[1]} partly, ${counts[2]} wrong`}>
      {total} <span className="cell-note">{goodShare(counts)}% good</span>
    </td>
  );
}

/** The exams a person studies with answers per mode, and the months of their activity. */
export default function PersonDetail({ userId }) {
  const detail = useFetch(() => api.userAnalysisOf(userId), [userId]);
  const months = detail.data ? trimmedMonths(detail.data.months) : [];

  return (
    <div className="person-detail">
      <Status fetch={detail} />
      {detail.data && (
        <>
          <h3 className="panel-title">{detail.data.name}</h3>
          {detail.data.exams.length === 0 ? (
            <p className="message">This person has not studied anything yet.</p>
          ) : (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Exam</th>
                    {MODES.map(mode => (
                      <th key={mode.key} className="number">
                        {mode.label}
                      </th>
                    ))}
                    <th className="number">Attempts</th>
                    <th>Last active</th>
                  </tr>
                </thead>
                <tbody>
                  {detail.data.exams.map(row => (
                    <tr key={row.exam}>
                      <td>{row.exam_code}</td>
                      {MODES.map(mode => (
                        <ModeCell key={mode.key} counts={row.answers[mode.key]} />
                      ))}
                      <td className="number">{row.attempts}</td>
                      <td>{row.last_active ? formatDateTime(row.last_active) : ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {months.length > 0 && (
            <>
              <h4 className="panel-title">By month</h4>
              <p className="hint">
                Attempts and hidden questions count in the month they happened. Practice and card answers carry no
                dates, so the last column only counts the exams last changed in that month.
              </p>
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Month</th>
                      <th className="number">Attempts</th>
                      <th className="number">Hidden</th>
                      <th className="number">Exams changed</th>
                    </tr>
                  </thead>
                  <tbody>
                    {months.map(item => (
                      <tr key={item.month}>
                        <td>{monthLabel(item.month)}</td>
                        <td className="number">{item.attempts}</td>
                        <td className="number">{item.hidden}</td>
                        <td className="number">{item.last_active_exams}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
