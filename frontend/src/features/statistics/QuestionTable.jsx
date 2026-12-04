import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import Icon from '../../shared/ui/Icon.jsx';
import Pagination from '../../shared/ui/Pagination.jsx';
import { MODES } from './summary.js';
import {
  DEFAULT_STAGE,
  MEMORY_FILTERS,
  buildRows,
  filterRows,
  pageCount,
  pageOf,
  sortWeakestFirst,
  viewUrl,
} from './rows.js';
import { MEMORY_GROUPS } from '../../domain/study/leitner.js';
import { tagCounts } from './tagList.js';

const labelOfGroup = value => MEMORY_GROUPS.find(group => group.value === value).label;

export default function QuestionTable({ questions, study, examUrl, onDelete }) {
  const [stage, setStage] = useState(DEFAULT_STAGE);
  const [tags, setTags] = useState([]);
  const [page, setPage] = useState(1);
  const all = useMemo(() => sortWeakestFirst(buildRows(questions, study)), [questions, study]);
  const known = tags.filter(name => Object.hasOwn(study.tags, name));
  const rows = useMemo(() => filterRows(all, stage, known), [all, stage, known.join('\n')]);
  const pages = pageCount(rows.length);
  const shown = pageOf(rows, Math.min(page, pages));

  const tagChoices = tagCounts(study);
  const toggleTag = name =>
    setTags(current => (current.includes(name) ? current.filter(tag => tag !== name) : [...current, name]));

  useEffect(() => setPage(1), [stage, tags]);

  return (
    <>
      <div className="catalog-head">
        {all.length > 0 && (
          <button
            type="button"
            className="button button-text"
            onClick={() =>
              onDelete(
                'Delete all your results?',
                'The results of every mode and every question of this exam are deleted and all memory boxes start over. Tags and difficult marks stay. This cannot be undone.',
                'Delete all',
                {},
              )
            }
          >
            Delete all
          </button>
        )}
      </div>
      <div className="stats-filters">
        <div className="stats-memory" role="group" aria-label="Show">
          {MEMORY_FILTERS.map(({ value, label }) => (
            <button
              key={value}
              type="button"
              className={`button button-text ${stage === value ? 'is-active' : ''}`}
              aria-pressed={stage === value}
              title={stage === value ? 'Click again to show every stage' : undefined}
              onClick={() => setStage(stage === value ? null : value)}
            >
              {label}
            </button>
          ))}
        </div>
        {tagChoices.length > 0 && (
          <div className="stats-memory stats-tag-choices" role="group" aria-label="My tags">
            {tagChoices.map(({ name, count }) => (
              <button
                key={name}
                type="button"
                className={`chip chip-tag stats-tag-button ${known.includes(name) ? 'is-active' : ''}`}
                aria-pressed={known.includes(name)}
                onClick={() => toggleTag(name)}
              >
                {name} ({count})
              </button>
            ))}
          </div>
        )}
      </div>
      {rows.length === 0 ? (
        <p className="hint">{all.length === 0 ? 'Nothing recorded yet.' : 'No question matches the filter.'}</p>
      ) : (
        <table className="data-table stats-table">
          <thead>
            <tr>
              <th>Question</th>
              {MODES.map(({ value, label }) => (
                <th key={value} className="number">
                  {label}
                </th>
              ))}
              <th>Memory</th>
              <th>Tags</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {shown.map(row => (
              <tr key={row.number}>
                <td className="stats-question">
                  <span className="stats-number">
                    {row.marked && (
                      <span aria-label="Marked difficult" title="Marked difficult">
                        ★{' '}
                      </span>
                    )}
                    #{row.number}
                  </span>{' '}
                  {row.area && <span className="chip">{row.area}</span>}
                  <span className="stats-preview">{row.preview}</span>
                </td>
                {MODES.map(({ value, label }) => {
                  const hasResults = row.cells[value].some(Boolean);
                  return (
                    <td key={value} className="number stats-count" data-label={label}>
                      <span className="stats-count-cell">
                        {row.cells[value].join('/')}
                        <button
                          type="button"
                          className="stats-count-delete"
                          disabled={!hasResults}
                          aria-label={`Delete the ${label.toLowerCase()} results of question ${row.number}`}
                          title={hasResults ? `Delete the ${label.toLowerCase()} results only` : 'No results to delete'}
                          onClick={() =>
                            onDelete(
                              `Delete the ${label.toLowerCase()} results of question ${row.number}?`,
                              `Only its ${label.toLowerCase()} results are deleted. The other modes keep theirs and the memory box stays as it is, unless no results are left in any mode.`,
                              'Delete',
                              { number: row.number, mode: value },
                            )
                          }
                        >
                          <Icon name="close" />
                        </button>
                      </span>
                    </td>
                  );
                })}
                <td data-label="Memory">
                  {labelOfGroup(row.group)} · box {row.box}
                </td>
                <td data-label="Tags">{row.tags.length > 0 ? row.tags.join(', ') : '–'}</td>
                <td className="catalog-actions">
                  <Link to={viewUrl(examUrl, row.number)} className="card-action">
                    View
                  </Link>
                  {row.hasResults && (
                    <button
                      type="button"
                      className="card-action is-danger"
                      onClick={() =>
                        onDelete(
                          `Delete the results of question ${row.number}?`,
                          'Its results in every mode are deleted and its memory box starts over. Tags and the difficult mark stay.',
                          'Delete',
                          { number: row.number },
                        )
                      }
                    >
                      Delete all
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="hint">Counts are good/partial/wrong answers.</p>
      {pages > 1 && <Pagination page={Math.min(page, pages)} pageCount={pages} onChange={setPage} />}
    </>
  );
}
