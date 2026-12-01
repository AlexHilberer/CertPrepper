import { useState } from 'react';
import { api } from '../../shared/lib/api.js';
import useAction from '../../shared/hooks/useAction.js';
import FormDialog from '../../shared/ui/FormDialog.jsx';
import { Field } from '../../shared/ui/FormBits.jsx';

/** Retires a question, optionally with the reason users will see. */
export default function RetireDialog({ question, onRetired, onClose }) {
  const [reason, setReason] = useState('');
  const retire = useAction({ label: 'Retiring the question', success: 'Question retired.' }, async () => {
    await api.retireQuestion(question.id, true, reason.trim(), question.version);
    onRetired(question);
    onClose();
  });

  return (
    <FormDialog
      title={`Retire question ${question.number}?`}
      onClose={onClose}
      onSubmit={retire.run}
      isBusy={retire.isBusy}
      error={retire.error}
      submitLabel="Retire"
      busyLabel="Retiring…"
    >
      <p>
        Question {question.number}
        {question.exam_code ? ` of ${question.exam_code}` : ''} stays in the bank but is hidden from practice and exams.
        You can reactivate it at any time.
      </p>
      <Field label="Why is it retired?" hint="Optional.">
        {control => (
          <textarea
            {...control}
            className="editor-textarea"
            rows={3}
            value={reason}
            onChange={event => setReason(event.target.value)}
          />
        )}
      </Field>
    </FormDialog>
  );
}
