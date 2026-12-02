import { stemPreview } from './rows.js';
import { Link } from 'react-router-dom';
import Icon from '../../shared/ui/Icon.jsx';
import { viewUrl } from './rows.js';

/** The questions the person hid for themselves, each with a button that brings it back. */
export default function HiddenQuestions({ questions, study, examUrl, onRestore }) {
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
              <Link to={viewUrl(examUrl, question.number)} className="card-action">
                View question
              </Link>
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
