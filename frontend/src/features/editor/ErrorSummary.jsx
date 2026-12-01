import { pluralize } from '../../shared/lib/format.js';
import { useId } from 'react';
import { focusField } from './focusField.js';
import usePopover from '../../shared/hooks/usePopover.js';

/** The footer's problem count; opens a list where each problem jumps to its field. */
export default function ErrorSummary({ problems }) {
  const popover = usePopover();
  const panelId = useId();
  if (!problems.length) return null;
  const isFormError = problems.length === 1 && problems[0].key === 'form';
  const label = isFormError ? problems[0].label : `${pluralize(problems.length, 'problem')} to fix`;
  return (
    <div className="error-summary" ref={popover.container}>
      <button
        type="button"
        className="error-count"
        aria-expanded={popover.isOpen}
        aria-controls={panelId}
        onClick={popover.toggle}
      >
        {label}
      </button>
      {popover.isOpen && (
        <ul id={panelId} className="error-summary-panel" aria-label="Problems to fix">
          {problems.map(problem => (
            <li key={problem.key}>
              {problem.id ? (
                <button
                  type="button"
                  className="error-summary-item"
                  onClick={() => {
                    popover.close();
                    focusField(problem.id);
                  }}
                >
                  <strong>{problem.label}</strong>
                  <span>{problem.message}</span>
                </button>
              ) : (
                <p className="error-summary-item">
                  <strong>{problem.label}</strong>
                  <span>{problem.message}</span>
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
