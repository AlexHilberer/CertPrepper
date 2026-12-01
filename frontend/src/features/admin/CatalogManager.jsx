import HelpTip from '../../shared/ui/HelpTip.jsx';
import { ADMIN_HELP } from './adminHelp.js';
import { useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { useAuth } from '../../shared/session/auth.jsx';
import ConfirmDeleteDialog from '../../domain/exam/ConfirmDeleteDialog.jsx';
import NewExamDialog from '../../domain/exam/NewExamDialog.jsx';
import NewProviderDialog from '../../domain/exam/NewProviderDialog.jsx';
import useAction from '../../shared/hooks/useAction.js';
import { mergeChange } from './catalogPending.js';
import AdminSection from './AdminSection.jsx';
import CollapsibleRow from './CollapsibleRow.jsx';
import ExamRow from './ExamRow.jsx';
import RenameExamDialog from './RenameExamDialog.jsx';
import LevelsEditor from './LevelsEditor.jsx';
import Status from '../../shared/ui/Status.jsx';
import { formatNumber, pluralize } from '../../shared/lib/format.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { searchExams } from '../../shared/lib/search.js';

export default function CatalogManager({ onChanged }) {
  const { refreshUser } = useAuth();
  const [search, setSearch] = useState('');
  const [dialog, setDialog] = useState(null);
  const [pending, setPending] = useState({});
  const providers = useFetch(api.providers, []);
  const exams = useFetch(api.allExams, []);
  const reload = () => {
    providers.reload();
    exams.reload();
    onChanged();
  };
  const closeAndReload = () => {
    setDialog(null);
    reload();
  };
  const pendingCount = Object.keys(pending).length;
  const examCount = slug => exams.data?.filter(exam => exam.provider === slug).length ?? 0;

  function changeExam(exam, patch) {
    setPending(current => mergeChange(current, exam, patch));
  }

  const save = useAction(async () => {
    for (const [slug, patch] of Object.entries(pending)) {
      await api.updateExam(slug, patch);
      setPending(({ [slug]: _, ...rest }) => rest);
    }
  });
  const saveChanges = async () => {
    await save.run();
    reload();
  };

  const removals = {
    'delete-provider': ({ provider }) => ({
      title: `Delete ${provider.name}?`,
      confirmText: provider.name,
      warning:
        'It is hidden for everyone, with all its exams and their questions. Only continue if the provider should be gone.',
      summary: (
        <>
          This hides <strong>{provider.name}</strong> with its {examCount(provider.slug)} exams and{' '}
          {formatNumber(provider.question_count)} questions.
        </>
      ),
      remove: () => api.deleteProvider(provider.slug),
    }),
    'delete-exam': ({ exam }) => ({
      title: `Delete ${exam.code}?`,
      confirmText: exam.code,
      warning:
        'It is hidden for everyone, with all its questions, case studies, flags and PDFs. Only continue if the exam should be gone.',
      summary: (
        <>
          This hides <strong>{exam.title}</strong> with all {formatNumber(exam.question_count)} questions, its areas,
          case studies and scenarios.
        </>
      ),
      remove: () => api.deleteExam(exam.slug),
    }),
  };
  const removal = dialog && removals[dialog.kind]?.(dialog);

  const visibleExams = exams.data ? (search.trim() ? searchExams(exams.data, search) : exams.data) : [];
  const visibleProviders =
    providers.data?.filter(
      provider =>
        !search.trim() ||
        visibleExams.some(exam => exam.provider === provider.slug) ||
        provider.name.toLowerCase().includes(search.toLowerCase()),
    ) ?? [];

  return (
    <AdminSection
      title="Providers &amp; exams"
      search={search}
      onSearch={setSearch}
      searchLabel="Search providers and exams"
      actions={
        <button type="button" className="button button-primary" onClick={() => setDialog({ kind: 'new-provider' })}>
          + Provider
        </button>
      }
    >
      <Status
        isLoading={(providers.isLoading || exams.isLoading) && !exams.data}
        error={providers.error ?? exams.error}
      />
      {exams.data &&
        visibleProviders.map(provider => {
          const providerExams = visibleExams
            .filter(exam => exam.provider === provider.slug)
            .sort((first, second) => first.code.localeCompare(second.code));
          return (
            <CollapsibleRow
              key={provider.slug}
              isOpen={Boolean(search.trim())}
              name={provider.name}
              meta={
                <span className="hint">
                  {examCount(provider.slug)} exams · {formatNumber(provider.question_count)} questions
                </span>
              }
              actions={
                <>
                  <button
                    type="button"
                    className="card-action"
                    onClick={() => setDialog({ kind: 'new-exam', provider })}
                  >
                    + Exam
                  </button>
                  <button
                    type="button"
                    className="card-action is-danger"
                    onClick={() => setDialog({ kind: 'delete-provider', provider })}
                  >
                    Delete
                  </button>
                </>
              }
            >
              <LevelsEditor key={(provider.levels ?? []).join('|')} provider={provider} onSaved={reload} />
              {providerExams.length === 0 ? (
                <p className="hint">No exams yet.</p>
              ) : (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Exam</th>
                      <th className="number">Questions</th>
                      <th>Level</th>
                      <th>Status</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {providerExams.map(exam => (
                      <ExamRow
                        key={exam.slug}
                        exam={exam}
                        change={pending[exam.slug] ?? {}}
                        levels={provider.levels ?? []}
                        onChange={patch => changeExam(exam, patch)}
                        onRename={() => setDialog({ kind: 'rename-exam', exam })}
                        onDelete={() => setDialog({ kind: 'delete-exam', exam })}
                      />
                    ))}
                  </tbody>
                </table>
              )}
            </CollapsibleRow>
          );
        })}
      {(pendingCount > 0 || save.error) && (
        <div className="catalog-savebar" role="status">
          <span>
            {save.error ? (
              <span className="field-error">{save.error.message}</span>
            ) : (
              `unsaved ${pluralize(pendingCount, 'change')}`
            )}
            <HelpTip label="unsaved changes">{ADMIN_HELP.pendingChanges}</HelpTip>
          </span>
          <button
            type="button"
            className="button button-text"
            onClick={() => {
              setPending({});
              save.clearError();
            }}
            disabled={save.isBusy}
          >
            Discard
          </button>
          <button
            type="button"
            className="button button-primary"
            onClick={saveChanges}
            disabled={save.isBusy || pendingCount === 0}
          >
            {save.isBusy ? 'Saving…' : `Save changes (${pendingCount})`}
          </button>
        </div>
      )}
      {dialog?.kind === 'new-provider' && (
        <NewProviderDialog onClose={() => setDialog(null)} onCreated={closeAndReload} />
      )}
      {dialog?.kind === 'new-exam' && (
        <NewExamDialog provider={dialog.provider} onClose={() => setDialog(null)} onCreated={closeAndReload} />
      )}
      {dialog?.kind === 'rename-exam' && (
        <RenameExamDialog exam={dialog.exam} onClose={() => setDialog(null)} onSaved={closeAndReload} />
      )}
      {removal && (
        <ConfirmDeleteDialog
          title={removal.title}
          confirmText={removal.confirmText}
          warning={removal.warning}
          onClose={() => setDialog(null)}
          onConfirm={async () => {
            await removal.remove();
            refreshUser();
            closeAndReload();
          }}
        >
          <p>{removal.summary}</p>
        </ConfirmDeleteDialog>
      )}
    </AdminSection>
  );
}
