import { pluralize } from '../../shared/lib/format.js';
import { useEffect, useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { addRow, isChanged, problemWith, questionsLeftWithoutArea, rowsFrom, toBody } from './areaDraft.js';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import ErrorNote from '../../shared/ui/ErrorNote.jsx';
import { MoveButtons } from '../../shared/ui/FormBits.jsx';
import Status from '../../shared/ui/Status.jsx';
import useAction from '../../shared/hooks/useAction.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { move } from '../../shared/lib/listOps.js';

/** Edits the areas of one exam; mount it with `key={exam}` so rows never carry over to another exam. */
export default function AreaEditor({ exam, onChanged, onDirtyChange, canRemove = true }) {
  const summary = useFetch(() => api.examAreas(exam), [exam]);
  const [draft, setDraft] = useState(null);
  const [serial, setSerial] = useState(0);
  const [isConfirmingSave, setIsConfirmingSave] = useState(false);
  const saved = summary.data?.areas ?? [];
  const rows = draft ?? rowsFrom(saved);
  const isDirty = draft !== null && isChanged(saved, draft);
  const problem = problemWith(rows);
  const lost = questionsLeftWithoutArea(saved, rows);

  useEffect(() => {
    onDirtyChange(isDirty);
    return () => onDirtyChange(false);
  }, [isDirty]);

  async function performSave() {
    await api.saveAreas(exam, toBody(rows));
    setDraft(null);
    summary.reload();
    onChanged();
  }
  const save = useAction({ label: 'Saving the areas', success: 'Areas saved.' }, performSave);
  const edit = change => setDraft(change(rows));

  if (!summary.data) return <Status fetch={summary} />;
  return (
    <>
      <ul className="area-edit-list">
        {rows.map((row, index) => (
          <li key={row.key}>
            <input
              className="editor-input"
              value={row.name}
              onChange={event =>
                edit(current =>
                  current.map(item => (item.key === row.key ? { ...item, name: event.target.value } : item)),
                )
              }
              aria-label={`Area ${index + 1} name`}
              placeholder="Area name"
            />
            <span className="hint">{pluralize(row.count, 'question')}</span>
            <MoveButtons
              index={index}
              count={rows.length}
              name={row.name || 'area'}
              onMove={offset => edit(current => move(current, index, offset))}
            />
            {canRemove && (
              <button
                type="button"
                className="card-action is-danger"
                onClick={() => edit(current => current.filter(item => item.key !== row.key))}
              >
                Remove
              </button>
            )}
          </li>
        ))}
      </ul>
      <div>
        <button
          type="button"
          className="button button-text"
          onClick={() => {
            edit(current => addRow(current, serial));
            setSerial(serial + 1);
          }}
        >
          + Add area
        </button>
      </div>
      {(isDirty || save.error) && (
        <div className="catalog-savebar" role="status">
          <span>
            {save.error ? (
              <ErrorNote error={save.error} />
            ) : (
              (problem ??
              (lost ? `Unsaved changes · ${pluralize(lost, 'question')} will lose their area` : 'Unsaved changes'))
            )}
          </span>
          <button
            type="button"
            className="button button-text"
            onClick={() => {
              setDraft(null);
              save.clearError();
            }}
            disabled={save.isBusy}
          >
            Discard
          </button>
          <button
            type="button"
            className="button button-primary"
            onClick={lost ? () => setIsConfirmingSave(true) : save.run}
            disabled={save.isBusy || Boolean(problem) || !isDirty}
          >
            {save.isBusy ? 'Saving…' : 'Save areas'}
          </button>
        </div>
      )}
      {isConfirmingSave && (
        <ConfirmDialog
          title="Save the areas?"
          message={`${pluralize(lost, 'question')} will be left without an area.`}
          confirmLabel="Save anyway"
          onConfirm={performSave}
          onClose={() => setIsConfirmingSave(false)}
        />
      )}
    </>
  );
}
