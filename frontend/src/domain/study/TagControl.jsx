import { useId, useState } from 'react';
import usePopover from '../../shared/hooks/usePopover.js';
import Icon from '../../shared/ui/Icon.jsx';
import Tooltip from '../../shared/ui/Tooltip.jsx';
import { cleanTag } from './studyRecord.js';

/**
 * The person's own tags and difficult mark on a question: a star to mark it and (with `canTag`) a Tags button
 * that opens a popup with the question's tags, a field to add one and a button to remove each. The tags are not
 * shown on the card itself. `study` comes from `useStudy().forQuestion(number)`.
 */
export default function TagControl({ study, canTag = true }) {
  const { isOpen, toggle, container } = usePopover();
  const [draft, setDraft] = useState('');
  const listId = useId();
  const suggestions = study.allTags.filter(name => !study.tags.includes(name));

  function addDraft(event) {
    event.preventDefault();
    const name = cleanTag(draft);
    if (!name) return;
    if (!study.tags.includes(name)) study.onChange([...study.tags, name]);
    setDraft('');
  }

  return (
    <span className="tag-control">
      <Tooltip
        text={
          study.isMarked
            ? 'Remove the difficult mark.'
            : 'Mark as difficult: it comes up more often in index cards and can be filtered.'
        }
      >
        <button
          type="button"
          className={`card-action star-button ${study.isMarked ? 'is-on' : ''}`}
          aria-pressed={study.isMarked}
          onClick={() => study.onChange(study.tags, !study.isMarked)}
        >
          <Icon name="star" />
          {study.isMarked ? 'Difficult' : 'Mark difficult'}
        </button>
      </Tooltip>
      {canTag && (
        <span className="tag-picker" ref={container}>
          <Tooltip text="Add your own tags to find and filter this question later.">
            <button type="button" className="card-action" onClick={toggle} aria-expanded={isOpen} aria-haspopup="true">
              <Icon name="tag" />
              {study.tags.length ? `Tags (${study.tags.length})` : 'Add tag'}
            </button>
          </Tooltip>
          {isOpen && (
            <div className="tag-panel">
              <form className="tag-new" onSubmit={addDraft}>
                <input
                  type="text"
                  list={listId}
                  value={draft}
                  maxLength={30}
                  placeholder="New tag"
                  aria-label="New tag"
                  autoFocus
                  onChange={event => setDraft(event.target.value)}
                />
                <datalist id={listId}>
                  {suggestions.map(name => (
                    <option key={name} value={name} />
                  ))}
                </datalist>
                <button type="submit" className="button" disabled={!cleanTag(draft)}>
                  Add
                </button>
              </form>
              {study.tags.length === 0 ? (
                <p className="hint">No tags on this question yet.</p>
              ) : (
                <ul className="tag-list" aria-label="Tags of this question">
                  {study.tags.map(name => (
                    <li key={name}>
                      <span className="chip chip-tag">{name}</span>
                      <button
                        type="button"
                        className="card-action"
                        aria-label={`Remove the tag ${name}`}
                        onClick={() => study.onChange(study.tags.filter(tag => tag !== name))}
                      >
                        <Icon name="close" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </span>
      )}
    </span>
  );
}
