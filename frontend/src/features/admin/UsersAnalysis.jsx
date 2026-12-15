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
  { key: 'exams_count', label: 'Exams' },
  { key: 'answers', label: 'Answers' },
  { key: 'attempts', label: 'Exam attempts' },
  { key: 'hidden', label: 'Hidden' },
  { key: 'last_seen_at', label: 'Last seen' },
];

/** Admin → Users analysis: what each person studies, by exam, mode and month, and the questions people hid. */
export default function UsersAnalysis() {
  const [view, setView] = useState('people');
  return (
    <>
      <div className="analysis-views" role="group" aria-label="Analysis view">
        {VIEWS.map(item => (
          <button
            key={item.id}
            type="button"
            className={`button button-text${view === item.id ? ' is-active' : ''}`}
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
        What each person studies. Answers are summed over all exams and modes; open a person for exams, modes and
        months.
      </p>
      <Status fetch={people} />
      {people.data && (
        <div className="data-table">
          <table className="analysis-table">
            <thead>
              <tr>
                {COLUMNS.map(column => (
                  <th
                    key={column.key}
                    aria-sort={sort === column.key ? (column.key === 'name' ? 'ascending' : 'descending') : undefined}
                  >
                    <button type="button" className="button button-text" onClick={() => setSort(column.key)}>
                      {column.label}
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
                      className="button button-text"
                      aria-expanded={selected === person.id}
                      onClick={() => setSelected(selected === person.id ? '' : person.id)}
                    >
                      {person.name}
                    </button>
                    <span className="hint"> {person.role}</span>
                  </td>
                  <td>{person.exams_count}</td>
                  <td>
                    {person.answers.practice} practice, {person.answers.exam} exam, {person.answers.cards} cards
                  </td>
                  <td>{person.attempts}</td>
                  <td>{person.hidden}</td>
                  <td>
                    {person.last_seen_at ? formatDateTime(person.last_seen_at) : <span className="hint">Never</span>}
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
