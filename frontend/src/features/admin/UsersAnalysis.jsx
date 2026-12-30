import { useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { formatDateTime } from '../../shared/lib/format.js';
import useFetch from '../../shared/hooks/useFetch.js';
import Status from '../../shared/ui/Status.jsx';
import HiddenQuestions from './HiddenQuestions.jsx';
import PersonDetail from './PersonDetail.jsx';
import { sortPeople } from './analysisMonths.js';

const VIEWS = [
  { id: 'people', label: 'People' },
  { id: 'hidden', label: 'Hidden questions' },
];
const COLUMNS = [
  { key: 'name', label: 'Person' },
  { key: 'exams_count', label: 'Exams', numeric: true },
  { key: 'practice', label: 'Practice', numeric: true },
  { key: 'exam', label: 'Exam', numeric: true },
  { key: 'cards', label: 'Cards', numeric: true },
  { key: 'attempts', label: 'Attempts', numeric: true },
  { key: 'hidden', label: 'Hidden', numeric: true },
  { key: 'last_seen_at', label: 'Last seen' },
];

/** Admin → Users analysis: what each person studies, by exam, mode and month, and the questions people hid. */
export default function UsersAnalysis() {
  const [view, setView] = useState('people');
  return (
    <>
      <div className="segmented review-tabs analysis-views" role="group" aria-label="Analysis view">
        {VIEWS.map(item => (
          <button
            key={item.id}
            type="button"
            className={view === item.id ? 'is-active' : ''}
            aria-pressed={view === item.id}
            onClick={() => setView(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      {view === 'people' ? <People /> : <HiddenQuestions />}
    </>
  );
}

function People() {
  const people = useFetch(() => api.userAnalysis(), []);
  const [sort, setSort] = useState('name');
  const [selected, setSelected] = useState('');
  const rows = sortPeople(people.data?.results ?? [], sort);

  return (
    <section className="exam-panel admin-card">
      <h2 className="panel-title">Users analysis</h2>
      <p className="hint">
        What each person studies: answers per mode over all exams. Open a person for the exams and months.
      </p>
      <Status fetch={people} />
      {people.data && (
        <div className="table-scroll">
          <table className="data-table analysis-table">
            <thead>
              <tr>
                {COLUMNS.map(column => (
                  <th
                    key={column.key}
                    className={column.numeric ? 'number' : undefined}
                    aria-sort={sort === column.key ? (column.key === 'name' ? 'ascending' : 'descending') : undefined}
                  >
                    <button type="button" className="sort-button" onClick={() => setSort(column.key)}>
                      {column.label}
                      <span aria-hidden="true" className="sort-arrow">
                        {sort === column.key ? (column.key === 'name' ? '\u25B4' : '\u25BE') : ''}
                      </span>
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(person => (
                <tr key={person.id} className={selected === person.id ? 'is-selected' : undefined}>
                  <td>
                    <button
                      type="button"
                      className="person-link"
                      aria-expanded={selected === person.id}
                      onClick={() => setSelected(selected === person.id ? '' : person.id)}
                    >
                      {person.name}
                    </button>
                    <span className="person-role">{person.role}</span>
                  </td>
                  <td className="number">{person.exams_count}</td>
                  <td className="number">{person.answers.practice}</td>
                  <td className="number">{person.answers.exam}</td>
                  <td className="number">{person.answers.cards}</td>
                  <td className="number">{person.attempts}</td>
                  <td className="number">{person.hidden}</td>
                  <td>
                    {person.last_seen_at ? (
                      formatDateTime(person.last_seen_at)
                    ) : (
                      <span className="cell-note">Never</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {selected && <PersonDetail key={selected} userId={selected} />}
    </section>
  );
}
