import HelpTip from '../../shared/ui/HelpTip.jsx';
import { ADMIN_HELP } from './adminHelp.js';
import { useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { useAuth } from '../../shared/session/auth.jsx';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import ErrorNote from '../../shared/ui/ErrorNote.jsx';
import QuestionPanel from '../../domain/question/QuestionPanel.jsx';
import ConfirmDeleteDialog from '../../domain/exam/ConfirmDeleteDialog.jsx';
import Status from '../../shared/ui/Status.jsx';
import { formatDateTime } from '../../shared/lib/format.js';
import useAction from '../../shared/hooks/useAction.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { TYPE_LABELS } from '../../domain/question/questionTypes.js';
import { preview } from '../../shared/lib/textPreview.js';
import Icon from '../../shared/ui/Icon.jsx';

const keyOf = row => row.slug ?? row.id;

/** One kind of deleted item as a table: a label per row, Restore and Delete for good, and optional extra buttons. */
function DeletedTable({ title, rows, renderLabel, extraActions, onRestore, onPurge, children }) {
  if (!rows?.length) return null;
  return (
    <>
      <h3>{title}</h3>
      {children}
      <table className="data-table">
        <tbody>
          {rows.map(row => (
            <tr key={keyOf(row)}>
              <td>{renderLabel(row)}</td>
              <td className="catalog-actions">
                {extraActions?.(row)}
                <button type="button" className="card-action" onClick={() => onRestore(row)}>
                  <Icon name="undo" />
                  Restore
                </button>
                <button type="button" className="card-action is-danger" onClick={() => onPurge(row)}>
                  <Icon name="trash" />
                  Delete for good
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

/** Confirms deleting an item for good: a plain confirmation for light items, typing the name for exams and providers. */
function PurgeDialog({ dialog, onClose, onPurged }) {
  const purge = () => api.purgeDeleted(dialog.kind, dialog.id);
  if (dialog.isLight)
    return (
      <ConfirmDialog
        title={`Delete ${dialog.name} for good?`}
        message="Its progress entries and uploaded images go too. This cannot be undone."
        confirmLabel="Delete for good"
        onConfirm={async () => {
          await purge();
          onPurged(`Deleted ${dialog.name} for good.`);
        }}
        onClose={onClose}
      />
    );
  return (
    <ConfirmDeleteDialog
      title={`Delete ${dialog.name} for good?`}
      confirmText={dialog.name}
      actionLabel="Delete for good"
      warning={
        'This removes the questions, panels, PDFs, progress, exam history, images and maintainer assignments ' +
        'that belong to it. It cannot be undone.'
      }
      onClose={onClose}
      onConfirm={async () => {
        await purge();
        onClose();
        onPurged(`${dialog.name} deleted for good.`);
      }}
    >
      <p>
        This permanently deletes <strong>{dialog.text}</strong>.
      </p>
    </ConfirmDeleteDialog>
  );
}

const questionName = question => `question ${question.number} of ${question.exam_code}`;

const purgeOfQuestion = question => ({
  kind: 'question',
  id: question.id,
  name: questionName(question),
  text: questionName(question),
  isLight: true,
});

export default function DeletedItems({ onChanged }) {
  const { refreshUser } = useAuth();
  const [dialog, setDialog] = useState(null);
  const [message, setMessage] = useState(null);
  const [viewing, setViewing] = useState(null);
  const deleted = useFetch(api.deletedItems, []);
  const data = deleted.data;
  const isEmpty = data && !data.questions.length && !data.exams.length && !data.providers.length;

  const action = useAction();
  const run = (kind, id, text) =>
    action.run(async () => {
      await api.restoreDeleted(kind, id);
      setMessage(text);
      deleted.reload();
      onChanged();
      refreshUser();
    });

  return (
    <section className="exam-panel admin-card">
      <h2 className="panel-title with-tip">
        Deleted items
        <HelpTip label="the trash">{ADMIN_HELP.deleted}</HelpTip>
      </h2>
      <p className="hint">
        Deleted questions, exams and providers are hidden from everyone. Restore them here, or delete them for good,
        which also removes everything that points at them.
      </p>
      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
      <ErrorNote error={action.error} />
      <Status fetch={deleted} />
      {isEmpty && <p className="message">Nothing is deleted.</p>}
      <DeletedTable
        title="Providers"
        rows={data?.providers}
        renderLabel={provider => (
          <>
            <strong>{provider.name}</strong>{' '}
            <span className="hint">
              {provider.exam_count} exams · deleted {formatDateTime(provider.deleted_at)}
            </span>
          </>
        )}
        onRestore={provider => run('provider', provider.slug, `${provider.name} restored with its exams.`)}
        onPurge={provider =>
          setDialog({
            kind: 'provider',
            id: provider.slug,
            name: provider.name,
            text: `${provider.name} and its ${provider.exam_count} exams`,
          })
        }
      />
      <DeletedTable
        title="Exams"
        rows={data?.exams}
        renderLabel={exam => (
          <>
            <span className="exam-code">{exam.code}</span> {exam.title}{' '}
            <span className="hint">
              {exam.question_count} questions · deleted {formatDateTime(exam.deleted_at)}
            </span>
          </>
        )}
        onRestore={exam => run('exam', exam.slug, `${exam.code} restored.`)}
        onPurge={exam =>
          setDialog({ kind: 'exam', id: exam.slug, name: exam.code, text: `${exam.title} with all its questions` })
        }
      />
      <DeletedTable
        title="Questions"
        rows={data?.questions}
        renderLabel={question => (
          <>
            <span className="exam-code">{question.exam_code}</span> #{question.number}{' '}
            <span className="hint">
              · {TYPE_LABELS[question.type]} · deleted {formatDateTime(question.deleted_at)}
              {question.deleted_by ? ` by ${question.deleted_by}` : ''}
            </span>
            <div className="problem-preview">{preview(question.stem)}</div>
          </>
        )}
        extraActions={question => (
          <button type="button" className="card-action" onClick={() => setViewing(question)}>
            <Icon name="eye" />
            View
          </button>
        )}
        onRestore={question =>
          run('question', question.id, `Question ${question.number} of ${question.exam_code} restored.`)
        }
        onPurge={question => setDialog(purgeOfQuestion(question))}
      >
        {data?.questions_total > data?.questions.length && (
          <p className="hint">
            Showing the newest {data.questions.length} of {data.questions_total}.
          </p>
        )}
      </DeletedTable>
      {viewing && (
        <QuestionPanel
          title={`${viewing.exam_code} #${viewing.number} (deleted)`}
          chips={
            <>
              <span className="chip">{TYPE_LABELS[viewing.type]}</span>
              <span className="hint">
                Deleted {formatDateTime(viewing.deleted_at)}
                {viewing.deleted_by ? ` by ${viewing.deleted_by}` : ''}
              </span>
            </>
          }
          load={() => api.deletedQuestion(viewing.id)}
          isRevealed={false}
          onClose={() => setViewing(null)}
          footer={() => (
            <>
              <button
                type="button"
                className="button button-primary"
                onClick={() => {
                  const { id, number, exam_code: code } = viewing;
                  setViewing(null);
                  run('question', id, `Question ${number} of ${code} restored.`);
                }}
              >
                <Icon name="undo" />
                Restore
              </button>
              <button
                type="button"
                className="button button-danger"
                onClick={() => {
                  setDialog(purgeOfQuestion(viewing));
                  setViewing(null);
                }}
              >
                <Icon name="trash" />
                Delete for good
              </button>
            </>
          )}
        />
      )}
      {dialog && (
        <PurgeDialog
          dialog={dialog}
          onClose={() => setDialog(null)}
          onPurged={text => {
            setMessage(text);
            deleted.reload();
            onChanged();
          }}
        />
      )}
    </section>
  );
}
