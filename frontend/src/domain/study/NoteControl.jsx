import { useState } from 'react';
import Icon from '../../shared/ui/Icon.jsx';
import NotesDialog from './NotesDialog.jsx';

/** The Notes button of an answered question; `note` is `useStudy().forQuestion(number).note`. */
export default function NoteControl({ note, number }) {
  const [isOpen, setIsOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className={`button button-text note-button ${note.has ? 'has-note' : ''}`}
        aria-haspopup="dialog"
        onClick={() => setIsOpen(true)}
      >
        <Icon name="edit" />
        {note.has ? 'My note' : 'Add note'}
      </button>
      {isOpen && <NotesDialog note={note} number={number} onClose={() => setIsOpen(false)} />}
    </>
  );
}
