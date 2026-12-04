import { useId, useState } from 'react';
import { cleanTag, suggestTags } from './studyRecord.js';

/**
 * A field to add a tag with the exam's existing tags offered while typing: the arrow keys move through them,
 * Enter adds the highlighted one (or the typed text), Escape closes the list.
 */
export default function TagInput({ allTags, onQuestion, onAdd }) {
  const [draft, setDraft] = useState('');
  const [active, setActive] = useState(-1);
  const [isOpen, setIsOpen] = useState(false);
  const listId = useId();
  const suggestions = isOpen ? suggestTags(allTags, onQuestion, draft) : [];

  function add(name) {
    const tag = cleanTag(name);
    if (!tag) return;
    onAdd(tag);
    setDraft('');
    setActive(-1);
  }

  function onKeyDown(event) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      setIsOpen(true);
      const count = suggestions.length || suggestTags(allTags, onQuestion, draft).length;
      if (count === 0) return;
      if (event.key === 'ArrowDown') setActive(current => (current + 1) % count);
      else setActive(current => (current <= 0 ? count - 1 : current - 1));
    } else if (event.key === 'Escape' && isOpen) {
      event.stopPropagation();
      setIsOpen(false);
      setActive(-1);
    }
  }

  function submit(event) {
    event.preventDefault();
    add(active >= 0 && suggestions[active] ? suggestions[active] : draft);
  }

  return (
    <form className="tag-new" onSubmit={submit}>
      <div className="tag-combobox">
        <input
          type="text"
          role="combobox"
          aria-expanded={suggestions.length > 0}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
          value={draft}
          maxLength={30}
          placeholder="New tag"
          aria-label="New tag"
          autoComplete="off"
          autoFocus
          onChange={event => {
            setDraft(event.target.value);
            setActive(-1);
            setIsOpen(true);
          }}
          onFocus={() => setIsOpen(true)}
          onKeyDown={onKeyDown}
        />
        {suggestions.length > 0 && (
          <ul className="tag-suggestions" id={listId} role="listbox" aria-label="Your tags in this exam">
            {suggestions.map((name, index) => (
              <li
                key={name}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === active}
                className={index === active ? 'is-active' : undefined}
                // keep the focus in the field so the next tag can be typed at once
                onMouseDown={event => event.preventDefault()}
                onClick={() => add(name)}
              >
                {name}
              </li>
            ))}
          </ul>
        )}
      </div>
      <button type="submit" className="button" disabled={!cleanTag(draft) && active < 0}>
        Add
      </button>
    </form>
  );
}
