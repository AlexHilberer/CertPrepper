import { useState } from 'react';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import QuestionPanel from '../../domain/question/QuestionPanel.jsx';
import Icon from '../../shared/ui/Icon.jsx';

/** Asks once before saving a question that looks like an existing one. */
export default function DuplicateConfirm({ match, examCode, onSave, onClose }) {
  const [isReviewing, setIsReviewing] = useState(false);
  const { question } = match;
  return (
    <>
      <ConfirmDialog
        title="Possible duplicate"
        message={`This looks like a duplicate of #${question.number}. Save anyway?`}
        confirmLabel="Save anyway"
        extraAction={
          <button type="button" className="button button-text" onClick={() => setIsReviewing(true)}>
            <Icon name="eye" />
            Review the match
          </button>
        }
        onConfirm={onSave}
        onClose={onClose}
      />
      {isReviewing && (
        <QuestionPanel
          question={question}
          title={`Question #${question.number}`}
          footer={() => (
            <span className="similar-note">
              {examCode} #{question.number}
            </span>
          )}
          onClose={() => setIsReviewing(false)}
        />
      )}
    </>
  );
}
