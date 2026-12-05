import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import TagControl from '../../domain/study/TagControl.jsx';
import { stemPreview } from './rows.js';

/**
 * The questions that carry one of the person's tags, each with the tag control, so tags can be added, changed
 * or removed question by question. A question whose tag was just removed stays in the list (dimmed) until the
 * person leaves, so the removal can be undone.
 */
export default function TagQuestions({ name, questions, study, forQuestion, examUrl, onView, onClose }) {
  const location = useLocation();
  const [numbers] = useState(() => new Set(study.tags[name] ?? []));
  const shown = questions.filter(question => numbers.has(question.number));

  return (
    <section className="exam-panel" aria-label={`Questions tagged ${name}`}>
      <div className="stats-tag-head">
        <h2 className="panel-title">
          Questions tagged <span className="chip chip-tag">{name}</span>
        </h2>
        <button type="button" className="button button-text" onClick={onClose}>
          Close
        </button>
      </div>
      <p className="hint">
        Add, change or remove tags on each question. A question you remove the tag from stays here until you close the
        list.
      </p>
      <ul className="stats-tag-questions">
        {shown.map(question => {
          const control = forQuestion(question.number);
          const has = (study.tags[name] ?? []).includes(question.number);
          return (
            <li key={question.id} className={has ? '' : 'is-removed'}>
              <div className="stats-tag-question">
                <strong>Question {question.number}</strong>
                {question.area && <span className="chip">{question.area}</span>}
                <span className="stats-preview">{stemPreview(question.stem)}</span>
              </div>
              <div className="stats-tag-row-actions">
                <button type="button" className="card-action" onClick={() => onView(question)}>
                  View question
                </button>
                {control && <TagControl study={control} />}
                {question.can_edit && (
                  <Link
                    to={`${examUrl}/questions/${question.id}/edit`}
                    state={{ from: location.pathname + location.search }}
                    className="card-action"
                  >
                    Edit question
                  </Link>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
