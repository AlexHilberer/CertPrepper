import Dialog from '../../shared/ui/Dialog.jsx';
import { DialogFooter } from '../../shared/ui/FormBits.jsx';
import Status from '../../shared/ui/Status.jsx';
import useFetch from '../../shared/hooks/useFetch.js';
import QuestionCard from './QuestionCard.jsx';
import { readOnlyQuestion } from './readOnly.js';

/**
 * The one panel that shows a question: header chips, `above(question)` blocks, the question (a read-only card with
 * the answer revealed unless `isRevealed` is false, or whatever `children(question)` renders) and footer buttons
 * from `footer(question)`; `note(question)` gives the card its private note (from `useStudy().forQuestion(n).note`). Give the question itself, or `load` (an async function): it runs when the panel opens.
 */
export default function QuestionPanel({
  title,
  chips,
  question = null,
  load,
  isRevealed = true,
  note,
  above,
  footer,
  children,
  onClose,
}) {
  const fetched = useFetch(() => (question ? Promise.resolve(null) : load()), [question]);
  const shown = question ?? fetched.data;
  return (
    <Dialog title={title} onClose={onClose} className="question-panel">
      <div className="dialog-body">
        {chips && <div className="question-panel-chips">{chips}</div>}
        <Status isLoading={!shown && fetched.isLoading} error={fetched.error} />
        {shown && above?.(shown)}
        {shown &&
          (children ? (
            children(shown)
          ) : (
            <QuestionCard question={readOnlyQuestion(shown)} isRevealedByDefault={isRevealed} note={note?.(shown)} />
          ))}
      </div>
      <DialogFooter onClose={onClose}>{shown && footer?.(shown)}</DialogFooter>
    </Dialog>
  );
}
