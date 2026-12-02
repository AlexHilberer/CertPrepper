import { pluralize } from '../../shared/lib/format.js';
import ContextPanel from '../../domain/question/ContextPanel.jsx';
import RichText from '../../shared/ui/RichText.jsx';
import { RENDERERS } from '../../domain/question/renderers/renderers.js';
import { maxPoints } from '../../domain/exam/examMode.js';
import TagControl from '../../domain/study/TagControl.jsx';

export default function ExamQuestion({ question, response, onChange, study, isUnseen = false, showNumber = false }) {
  const Renderer = RENDERERS[question.type];
  const points = maxPoints(question);
  return (
    <article className="question-card">
      <header className="question-header">
        {showNumber && <span className="question-number">{question.number}</span>}
        <span className="chip">{pluralize(points, 'point')}</span>
        {isUnseen && (
          <span className="chip chip-primary" title="You have not answered this question in any mode yet">
            Not seen
          </span>
        )}
        {study && <TagControl study={study} canTag={false} />}
      </header>
      {question.panel && <ContextPanel panel={question.panel} />}
      <RichText markdown={question.stem} className="question-stem" />
      {question.type === 'answer_reveal' ? (
        <p className="hint">
          Work out your answer. After the exam you will see the solution and say whether you were right.
        </p>
      ) : (
        <Renderer question={question} response={response} onChange={onChange} isRevealed={false} />
      )}
    </article>
  );
}
