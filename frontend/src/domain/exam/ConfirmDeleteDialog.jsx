import { useState } from 'react';
import FormDialog from '../../shared/ui/FormDialog.jsx';
import useAction from '../../shared/hooks/useAction.js';

/**
 * Asks the admin to type `confirmText` before running `onConfirm`; `warning` says what happens,
 * `actionLabel` names the button.
 */
export default function ConfirmDeleteDialog({
  title,
  confirmText,
  onConfirm,
  onClose,
  children,
  warning = 'This cannot be undone.',
  actionLabel = 'Delete',
}) {
  const [typed, setTyped] = useState('');
  const remove = useAction(onConfirm);

  return (
    <FormDialog
      title={title}
      onClose={onClose}
      onSubmit={remove.run}
      isBusy={remove.isBusy}
      error={remove.error}
      submitLabel={actionLabel}
      busyLabel="Working…"
      tone="danger"
      isDisabled={typed.trim() !== confirmText}
    >
      <div className="delete-warning">
        {children}
        <p>{warning}</p>
      </div>
      <label className="editor-field">
        <span className="editor-label">
          Type <strong>{confirmText}</strong> to confirm
        </span>
        <input
          className="editor-input"
          value={typed}
          onChange={event => setTyped(event.target.value)}
          aria-label="Confirmation"
          autoFocus
          autoComplete="off"
        />
      </label>
    </FormDialog>
  );
}
