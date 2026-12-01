import { pluralize } from '../../shared/lib/format.js';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import useFetch from '../../shared/hooks/useFetch.js';
import useIsStale from '../../shared/hooks/useIsStale.js';
import { StatusChip } from '../../domain/question/StatusChips.jsx';
import { PANEL_KIND_LABELS } from '../../domain/question/questionTypes.js';
import ExamScopedTab from '../../domain/exam/ExamScopedTab.jsx';
import useMaintainedExams from '../../shared/hooks/useMaintainedExams.js';
import RichText from '../../shared/ui/RichText.jsx';
import Chip from '../../shared/ui/Chip.jsx';
import Status from '../../shared/ui/Status.jsx';
import PanelEditDialog from './PanelEditDialog.jsx';
import Icon from '../../shared/ui/Icon.jsx';

const hasPanels = exam => exam.has_panels;

/**
 * Every case study and scenario of the exams the person maintains (admins: all exams), to read and
 * correct; the questions that use one stay linked.
 */
export default function PanelsManager({ exam }) {
  const [editing, setEditing] = useState(null);
  const scope = useMaintainedExams({ filter: hasPanels });
  const panels = useFetch(() => (exam ? api.examPanels(exam) : Promise.resolve([])), [exam]);
  const isSwitching = useIsStale(panels.data, exam);
  const provider = scope.all.find(item => item.slug === exam)?.provider;

  return (
    <ExamScopedTab
      className="panels-manager"
      scope={scope}
      exam={exam}
      showPicker={false}
      chooseMessage="Choose an exam above to see its case studies and scenarios."
      noneMessage="None of your exams has case studies or scenarios."
    >
      <Status isLoading={(panels.isLoading && !panels.data) || isSwitching} error={panels.error} />
      {!isSwitching && panels.data?.length === 0 && (
        <p className="message">This exam has no case studies or scenarios.</p>
      )}
      <ul className="panel-admin-list">
        {(isSwitching ? [] : panels.data)?.map(panel => (
          <li key={panel.id} className="card panel-admin-item">
            <div className="panel-admin-head">
              <span className="chip">{PANEL_KIND_LABELS[panel.kind] ?? panel.kind}</span>
              <strong>{panel.title}</strong>
              <span className="hint">{pluralize(panel.questions, 'question')}</span>
              <button type="button" className="button" onClick={() => setEditing(panel)}>
                <Icon name="edit" />
                Edit
              </button>
            </div>
            {panel.question_list.length > 0 && (
              <details className="panel-questions">
                <summary>Questions ({panel.question_list.length})</summary>
                <ul>
                  {panel.question_list.map(question => (
                    <li key={question.id}>
                      <Link
                        to={`/${provider}/${exam}/questions/${question.id}/edit?review=1`}
                        className="panel-question-link"
                      >
                        <Icon name="edit" />#{question.number}
                      </Link>
                      <StatusChip status={question.status} />
                      {question.retired && <Chip tone="warning">Retired</Chip>}
                      {question.area && <span className="chip">{question.area}</span>}
                      <span className="panel-question-preview">{question.preview}</span>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            <details>
              <summary>Show the text</summary>
              <RichText
                markdown={panel.is_html ? undefined : panel.text}
                html={panel.is_html ? panel.text : undefined}
                className="context-body"
              />
            </details>
          </li>
        ))}
      </ul>
      {editing && (
        <PanelEditDialog exam={exam} panel={editing} onSaved={panels.reload} onClose={() => setEditing(null)} />
      )}
    </ExamScopedTab>
  );
}
