import { pluralize } from '../../shared/lib/format.js';
import { useState } from 'react';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import SectionTitle from './SectionTitle.jsx';
import { tagCounts } from './tagList.js';

export default function TagManager({ study, selected, onOpen, onRename, onDelete }) {
  const [editing, setEditing] = useState(null);
  const [draft, setDraft] = useState('');
  const [deleting, setDeleting] = useState(null);
  const tags = tagCounts(study);

  const startRename = name => {
    setEditing(name);
    setDraft(name);
  };
  const submit = async event => {
    event.preventDefault();
    const to = draft.trim();
    const from = editing;
    setEditing(null);
    if (to && to !== from) await onRename(from, to);
  };

  return (
    <section className="exam-panel" aria-label="My tags">
      <SectionTitle icon="tag">My tags</SectionTitle>
      <p className="hint">
        Click a tag to see its questions and change their tags. Renaming a tag to the name of another tag merges the
        two.
      </p>
      {tags.length === 0 ? (
        <p className="hint">You have no tags yet.</p>
      ) : (
        <ul className="stats-tags">
          {tags.map(({ name, count }) => (
            <li key={name}>
              {editing === name ? (
                <form className="stats-rename" onSubmit={submit}>
                  <input
                    value={draft}
                    onChange={event => setDraft(event.target.value)}
                    aria-label={`New name for ${name}`}
                    maxLength={40}
                    autoFocus
                  />
                  <button type="submit" className="button button-primary">
                    Save
                  </button>
                  <button type="button" className="button button-text" onClick={() => setEditing(null)}>
                    Cancel
                  </button>
                </form>
              ) : (
                <>
                  <span className="stats-tag-name">
                    <button
                      type="button"
                      className={`chip chip-tag stats-tag-button ${selected === name ? 'is-active' : ''}`}
                      onClick={() => onOpen(name)}
                      aria-label={`Show the questions tagged ${name}`}
                    >
                      {name}
                    </button>{' '}
                    {pluralize(count, 'question')}
                  </span>
                  <span className="stats-tag-actions">
                    <button type="button" className="button button-text" onClick={() => startRename(name)}>
                      Rename
                    </button>
                    <button type="button" className="button button-text" onClick={() => setDeleting(name)}>
                      Delete
                    </button>
                  </span>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {deleting && (
        <ConfirmDialog
          title={`Delete the tag "${deleting}"?`}
          message="The tag is removed from all its questions. The questions and their results stay."
          onConfirm={() => onDelete(deleting)}
          onClose={() => setDeleting(null)}
        />
      )}
    </section>
  );
}
