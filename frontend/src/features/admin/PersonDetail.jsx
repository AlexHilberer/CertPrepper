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
  if (total === 0) return <td className="hint">–</td>;
  return (
    <td title={`${counts[0]} good, ${counts[1]} partly, ${counts[2]} wrong`}>
      {total} <span className="hint">({goodShare(counts)}% good)</span>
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
            <div className="data-table">
              <table>
                <thead>
                  <tr>
                    <th>Exam</th>
                    {MODES.map(mode => (
                      <th key={mode.key}>{mode.label} answers</th>
                    ))}
                    <th>Exam attempts</th>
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
                      <td>{row.attempts}</td>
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
                Exam attempts and hidden questions are counted in the month they happened. Practice and card answers
                carry no dates, so they only show how many exams were last changed in a month (a tag or note counts
                too).
              </p>
              <div className="data-table">
                <table>
                  <thead>
                    <tr>
                      <th>Month</th>
                      <th>Exam attempts</th>
                      <th>Hidden questions</th>
                      <th>Exams last changed (practice, cards)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {months.map(item => (
                      <tr key={item.month}>
                        <td>{monthLabel(item.month)}</td>
                        <td>{item.attempts}</td>
                        <td>{item.hidden}</td>
                        <td>{item.last_active_exams}</td>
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
