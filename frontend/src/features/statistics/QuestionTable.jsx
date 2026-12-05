import { useEffect, useMemo, useState } from 'react';
import Icon from '../../shared/ui/Icon.jsx';
import Pagination from '../../shared/ui/Pagination.jsx';
import { MODES } from './summary.js';
import { NO_FILTER, STAGE_FILTERS, buildRows, filterRows, pageCount, pageOf, sortWeakestFirst } from './rows.js';
import { MEMORY_GROUPS } from '../../domain/study/leitner.js';
import { tagCounts } from './tagList.js';
import FilterChips from './FilterChips.jsx';

const labelOfGroup = value => MEMORY_GROUPS.find(group => group.value === value).label;

export default function QuestionTable({ questions, study, onView, onDelete }) {
  const [filter, setFilter] = useState(NO_FILTER);
  const [page, setPage] = useState(1);
  const all = useMemo(() => sortWeakestFirst(buildRows(questions, study)), [questions, study]);
  const byNumber = useMemo(() => new Map(questions.map(question => [question.number, question])), [questions]);
  const tagChoices = tagCounts(study);
  const tags = filter.tags.filter(name => Object.hasOwn(study.tags, name));
  const rows = useMemo(
    () => filterRows(all, { ...filter, tags }),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the tags are compared by content
    [all, filter.marked, filter.stages, tags.join('\n')],
  );
  const pages = pageCount(rows.length);
  const shown = pageOf(rows, Math.min(page, pages));
  const toggle = (key, value) =>
    setFilter(current => ({
      ...current,
      [key]: current[key].includes(value) ? current[key].filter(item => item !== value) : [...current[key], value],
    }));
  const countOf = test => all.filter(test).length;

  useEffect(() => setPage(1), [filter]);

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
        <div className="stats-filter-group" role="group" aria-label="Difficult">
          <span className="stats-filter-label">Difficult</span>
          <div className="stats-filter-chips">
            <button
              type="button"
              className={`chip chip-tag stats-tag-button ${filter.marked ? 'is-active' : ''}`}
              aria-pressed={filter.marked}
              onClick={() => setFilter(current => ({ ...current, marked: !current.marked }))}
            >
              Marked as difficult <span className="stats-filter-count">{countOf(row => row.marked)}</span>
            </button>
          </div>
        </div>
        <FilterChips
          label="How well I know it"
          options={STAGE_FILTERS.map(({ value, label }) => ({
            value,
            label,
            count: countOf(row => row.group === value),
          }))}
          chosen={filter.stages}
          onToggle={value => toggle('stages', value)}
        />
        <FilterChips
          label="My tags"
          options={tagChoices.map(({ name, count }) => ({ value: name, label: name, count }))}
          chosen={tags}
          onToggle={value => toggle('tags', value)}
        />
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
                  <button type="button" className="card-action" onClick={() => onView(byNumber.get(row.number))}>
                    View
                  </button>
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
