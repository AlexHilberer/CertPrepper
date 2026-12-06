import { useEffect, useRef, useState } from 'react';
import { api } from '../../shared/lib/api.js';
import useFetch from '../../shared/hooks/useFetch.js';
import Dialog from '../../shared/ui/Dialog.jsx';
import { DialogFooter } from '../../shared/ui/FormBits.jsx';
import MarkdownField from '../../shared/ui/MarkdownField.jsx';
import RichText from '../../shared/ui/RichText.jsx';
import Status from '../../shared/ui/Status.jsx';

const SAVE_DELAY_MS = 800;
const MAX_CHARS = 5000;

/** The person's private note on one question: rendered when read, Markdown when edited, saved as they type. */
export default function NotesDialog({ note, number, onClose }) {
  const fetched = useFetch(() => api.note(note.exam, number), [note.exam, number]);
  const [text, setText] = useState('');
  const [mode, setMode] = useState(null);
  const [state, setState] = useState('saved');
  const [error, setError] = useState(null);
  const saved = useRef('');
  const latest = useRef('');

  useEffect(() => {
    if (fetched.data === null) return;
    saved.current = latest.current = fetched.data.text;
    setText(fetched.data.text);
    setMode(fetched.data.text ? 'view' : 'edit');
  }, [fetched.data]);

  async function save() {
    const sent = latest.current;
    if (sent === saved.current) return true;
    setState('saving');
    try {
      const result = await api.saveNote(note.exam, number, sent);
      saved.current = sent;
      note.onSaved(Boolean(result.text));
      setError(null);
      setState(latest.current === sent ? 'saved' : 'unsaved');
      return true;
    } catch (failure) {
      setError(failure.message);
      setState('unsaved');
      return false;
    }
  }

  useEffect(() => {
    if (state !== 'unsaved' || error) return;
    const timer = setTimeout(save, SAVE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [text, state, error]);

  function change(next) {
    latest.current = next;
    setText(next);
    setError(null);
    setState('unsaved');
  }

  async function close() {
    if (await save()) onClose();
  }

  return (
    <Dialog title={`My note on question ${number}`} onClose={close} className="notes-dialog">
      <div className="dialog-body">
        <Status isLoading={mode === null && fetched.isLoading} error={fetched.error} />
        {mode === 'view' && (text ? <RichText markdown={text} /> : <p className="hint">No note yet.</p>)}
        {mode === 'edit' && (
          <>
            <MarkdownField
              id="note-text"
              label="Note"
              value={text}
              onChange={change}
              rows={6}
              hasPreview={false}
              hasImages={false}
              placeholder="Write down what you want to remember about this question. Only you can see it."
              error={text.length > MAX_CHARS ? `At most ${MAX_CHARS} characters.` : null}
            />
            <p className="hint note-status" role="status">
              {state === 'saving' ? 'Saving…' : state === 'saved' ? 'Saved' : 'Not saved yet'} · {text.length} /{' '}
              {MAX_CHARS}
            </p>
          </>
        )}
        {error && (
          <p className="message message-error" role="alert">
            The note could not be saved: {error}
          </p>
        )}
      </div>
      <DialogFooter onClose={close}>
        {mode === 'view' && (
          <button type="button" className="button button-primary" onClick={() => setMode('edit')}>
            Edit
          </button>
        )}
        {mode === 'edit' && text && (
          <button
            type="button"
            className="button button-primary"
            onClick={async () => (await save()) && setMode('view')}
          >
            Done
          </button>
        )}
      </DialogFooter>
    </Dialog>
  );
}
