import usePopover from '../../shared/hooks/usePopover.js';
import Icon from '../../shared/ui/Icon.jsx';
import Tooltip from '../../shared/ui/Tooltip.jsx';
import TagInput from './TagInput.jsx';
import { visibleTags } from './studyRecord.js';

const SHOWN_TAGS = 3;

/**
 * The person's own tags and difficult mark on a question: a star to mark it and (with `canTag`) a Tags button
 * that opens a popup with a field to add a tag and a button to remove each. The first tags show as chips
 * beside the button. `study` comes from `useStudy().forQuestion(number)`.
 */
export default function TagControl({ study, canTag = true }) {
  const { isOpen, toggle, container } = usePopover();

  function addTag(name) {
    if (!study.tags.includes(name)) study.onChange([...study.tags, name]);
  }

  const { shown, more } = visibleTags(study.tags, SHOWN_TAGS);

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
              {study.tags.length ? 'Tags' : 'Add tag'}
            </button>
          </Tooltip>
          {isOpen && (
            <div className="tag-panel">
              <TagInput allTags={study.allTags} onQuestion={study.tags} onAdd={addTag} />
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
      {canTag && shown.length > 0 && (
        <span className="tag-chips" aria-label="Tags of this question">
          {shown.map(name => (
            <span key={name} className="chip chip-tag">
              {name}
            </span>
          ))}
          {more > 0 && <span className="chip">+{more}</span>}
        </span>
      )}
    </span>
  );
}
