import { pluralize } from '../../shared/lib/format.js';
import { useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { PANEL_KIND_LABELS } from '../../domain/question/questionTypes.js';
import FormDialog from '../../shared/ui/FormDialog.jsx';
import { Field } from '../../shared/ui/FormBits.jsx';
import MarkdownField from '../../shared/ui/MarkdownField.jsx';
import useAction from '../../shared/hooks/useAction.js';

/**
 * Edits the title, kind and text of a case study or scenario; its id stays, so the questions that
 * use it stay linked.
 */
export default function PanelEditDialog({ exam, panel, onSaved, onClose }) {
  const [title, setTitle] = useState(panel.title);
  const [kind, setKind] = useState(panel.kind);
  const [text, setText] = useState(panel.text);
  const save = useAction(
    { label: 'Saving the text', success: 'Saved. The PDFs of this exam are rebuilt the next time they are built.' },
    async () => {
      await api.updatePanel(exam, panel.id, { title, kind, text });
      onSaved();
      onClose();
    },
  );

  return (
    <FormDialog
      title={`Edit ${panel.title}`}
      className="is-wide"
      onClose={onClose}
      onSubmit={save.run}
      isBusy={save.isBusy}
      error={save.error}
      submitLabel="Save"
      isDisabled={!title.trim() || !text.trim()}
    >
      <p className="hint">
        {pluralize(panel.questions, 'question')} use this {panel.kind.replace('_', ' ')}; they stay linked whatever you
        change here.
      </p>
      <Field id="panel-title" label="Title" isRequired>
        {control => (
          <input
            {...control}
            className="editor-input"
            value={title}
            onChange={event => setTitle(event.target.value)}
            maxLength={255}
          />
        )}
      </Field>
      <Field id="panel-kind" label="Kind">
        {control => (
          <select {...control} value={kind} onChange={event => setKind(event.target.value)}>
            {Object.entries(PANEL_KIND_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        )}
      </Field>
      <MarkdownField id="panel-text" label="Text" value={text} onChange={setText} rows={14} isRequired />
      {panel.is_html && (
        <p className="hint">This text was stored as HTML. It is shown as written here; saving keeps it as it is.</p>
      )}
    </FormDialog>
  );
}
