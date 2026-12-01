import Dialog from './Dialog.jsx';
import ErrorNote from './ErrorNote.jsx';
import { DialogFooter } from './FormBits.jsx';

/**
 * A dialog around one form: `children` are the fields, `error` (an Error or a message) shows under them, and the
 * footer is Cancel plus a submit button that calls `onSubmit`. `footerExtra` are buttons before Cancel.
 */
export default function FormDialog({
  title,
  className,
  onClose,
  onSubmit,
  isBusy,
  error,
  submitLabel,
  busyLabel = 'Saving…',
  isDisabled = false,
  tone,
  footerExtra,
  children,
}) {
  return (
    <Dialog title={title} className={className} onClose={onClose} isBusy={isBusy}>
      <form
        className="dialog-form"
        onSubmit={event => {
          event.preventDefault();
          onSubmit();
        }}
        noValidate
      >
        <div className="dialog-body">
          {children}
          <ErrorNote error={error} />
        </div>
        <DialogFooter
          onClose={onClose}
          isBusy={isBusy}
          submitLabel={submitLabel}
          busyLabel={busyLabel}
          isDisabled={isDisabled}
          tone={tone}
        >
          {footerExtra}
        </DialogFooter>
      </form>
    </Dialog>
  );
}
