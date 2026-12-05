import { stemPreview } from './rows.js';
import Icon from '../../shared/ui/Icon.jsx';

/** The questions the person hid for themselves, each with a button that brings it back. */
export default function HiddenQuestions({ questions, study, onView, onRestore }) {
  const shown = questions.filter(question => study.hidden.includes(question.number));
  return (
    <>
      <p className="hint">You hid these for yourself. They do not show up in any study mode until you restore them.</p>
      <ul className="stats-tag-questions">
        {shown.map(question => (
          <li key={question.id}>
            <div className="stats-tag-question">
              <strong>Question {question.number}</strong>
              {question.area && <span className="chip">{question.area}</span>}
              <span className="stats-preview">{stemPreview(question.stem)}</span>
            </div>
            <div className="stats-tag-row-actions">
              <button type="button" className="card-action" onClick={() => onView(question)}>
                View question
              </button>
              <button type="button" className="card-action" onClick={() => onRestore(question.number)}>
                <Icon name="undo" />
                Restore
              </button>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
