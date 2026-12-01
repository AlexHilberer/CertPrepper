import { pluralize } from '../../shared/lib/format.js';
import { MODES } from './summary.js';
import Icon from '../../shared/ui/Icon.jsx';
import SectionTitle from './SectionTitle.jsx';

/** How many difficult marks sit on questions with results in a mode (the mark itself belongs to no mode). */
export const marksIn = (study, mode) => study.marked.filter(number => study.stats[String(number)]?.[mode]).length;

/** Removing the difficult marks: all, or only on the questions answered in one mode. */
export default function MarkManager({ study, onRemove }) {
  if (study.marked.length === 0) return null;
  const choices = [
    { mode: null, label: 'All marks', count: study.marked.length },
    ...MODES.map(({ value, label }) => ({
      mode: value,
      label: `Answered in ${label.toLowerCase()}`,
      count: marksIn(study, value),
    })),
  ];
  return (
    <section className="exam-panel" aria-label="Difficult marks">
      <SectionTitle icon="star">Marked as difficult</SectionTitle>
      <p className="hint">
        You marked {pluralize(study.marked.length, 'question')}. A mark belongs to the question, so a mode can only
        remove it from the questions you answered there.
      </p>
      <ul className="stats-mark-list">
        {choices.map(({ mode, label, count }) => (
          <li key={mode ?? 'all'}>
            <span>
              {label} <span className="hint">({count})</span>
            </span>
            <button
              type="button"
              className="card-action is-danger"
              disabled={count === 0}
              onClick={() => onRemove(mode, label, count)}
            >
              <Icon name="trash" />
              Remove
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
