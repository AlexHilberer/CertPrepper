import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import Chip from '../../shared/ui/Chip.jsx';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import Status from '../../shared/ui/Status.jsx';
import useFetch from '../../shared/hooks/useFetch.js';
import { preview } from '../../shared/lib/textPreview.js';
import { OUTCOME_TONES, flagKindLabel, outcomeLabel } from '../../domain/question/flags.js';
import { activityText, groupFlags } from './flagThread.js';

/** A person's own flags as cards that open the conversation; new answers and open flags come first. */
export default function MyFlags() {
  const flags = useFetch(() => api.myFlags(), []);
  const groups = flags.data ? groupFlags(flags.data.results) : [];
  const [isClearing, setIsClearing] = useState(false);
  const answered = groups.find(group => group.key === 'answered')?.items ?? [];

  return (
    <>
      <PageTitle>My flags</PageTitle>
      <p className="editor-intro">
        Questions you reported. Open a flag to see the whole question and talk to a maintainer.
      </p>
      <Status fetch={flags} />
      {flags.data && groups.length === 0 && (
        <p className="message">No flags yet. Use Flag on a question when something looks outdated or wrong.</p>
      )}
      {groups.map(group => (
        <section key={group.key} className="flag-group" aria-label={group.title}>
          <h2 className="panel-title">
            {group.title} <span className="chip">{group.items.length}</span>
            {group.key === 'answered' && (
              <button type="button" className="button button-text flag-clear" onClick={() => setIsClearing(true)}>
                Remove all
              </button>
            )}
          </h2>
          <ul className="flag-cards">
            {group.items.map(flag => (
              <li key={flag.id}>
                <Link to={`/flags/${flag.exam_slug}/${flag.id}`} className={`flag-card ${flag.seen ? '' : 'is-new'}`}>
                  <span className="flag-item-head">
                    <span className="exam-code">{flag.exam_code}</span>
                    <strong>Question {flag.number}</strong>
                    <Chip tone={OUTCOME_TONES[flag.status]}>{outcomeLabel(flag)}</Chip>
                    {!flag.seen && <Chip tone="warning">New answer</Chip>}
                  </span>
                  <span className="flag-card-stem">{preview(flag.stem)}</span>
                  <span className="hint">
                    {flagKindLabel(flag.kind)} · {activityText(flag)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {isClearing && (
        <ConfirmDialog
          title="Remove all answered flags?"
          message="The answered flags and their conversations are deleted from your list. The questions and the decisions stay as they are."
          confirmLabel="Remove all"
          actionLabel="Removing the flags"
          successMessage="Flags removed."
          onConfirm={async () => {
            await Promise.all(answered.map(flag => api.withdrawFlag(flag.exam, flag.id)));
            flags.reload();
          }}
          onClose={() => setIsClearing(false)}
        />
      )}
    </>
  );
}
