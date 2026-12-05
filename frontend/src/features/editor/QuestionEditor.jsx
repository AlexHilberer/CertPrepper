import { useMemo, useState } from 'react';
import Breadcrumbs from '../../shared/ui/Breadcrumbs.jsx';
import Dialog from '../../shared/ui/Dialog.jsx';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import Status from '../../shared/ui/Status.jsx';
import DuplicateConfirm from './DuplicateConfirm.jsx';
import EditorFooter from './EditorFooter.jsx';
import EditorRail from './EditorRail.jsx';
import { useNewSessionId } from '../question-form/assistant/useQuestionHelper.js';
import useDraftHelper from '../question-form/useDraftHelper.js';
import QuestionForm from '../question-form/QuestionForm.jsx';
import { EDITOR_HELP } from '../question-form/editorHelp.js';
import { sessionKeyFor } from '../question-form/assistant/helperHistory.js';
import PanelPicker from './PanelPicker.jsx';
import SectionCard from '../question-form/SectionCard.jsx';
import { draftToQuestion } from '../../domain/question/draftConvert.js';
import PreviousVersion from '../../domain/question/PreviousVersion.jsx';
import QuestionCheck from '../../domain/check/QuestionCheck.jsx';
import { problemsIn } from '../question-form/editorProblems.js';
import useMediaQuery from '../../shared/hooks/useMediaQuery.js';
import useQuestionEditor from './useQuestionEditor.js';
import useSimilarQuestions from './useSimilarQuestions.js';
import { strongMatch } from '../../domain/question/similarity.js';

export default function QuestionEditor() {
  const editor = useQuestionEditor();
  const {
    providerSlug,
    examSlug,
    isEditing,
    exam,
    existing,
    draft,
    setDraft,
    update,
    errors,
    liveProblems,
    problems,
    areas,
  } = editor;
  const similar = useSimilarQuestions(examSlug, draft, existing.data?.number);
  const isWide = useMediaQuery('(min-width: 1100px)');
  const [railTab, setRailTab] = useState('preview');
  const [isSheetOpen, setIsSheetOpen] = useState(false);
  const [isDiscarding, setIsDiscarding] = useState(false);
  const freshSession = useNewSessionId();
  const isReady = Boolean(exam.data) && (!isEditing || Boolean(existing.data?.can_edit));
  const showAssistant = () => {
    setRailTab('assistant');
    if (!isWide) setIsSheetOpen(true);
  };
  const helper = useDraftHelper({
    examSlug,
    sessionKey: sessionKeyFor({ questionId: editor.questionId, newId: freshSession }),
    draft,
    setDraft,
    onPaste: showAssistant,
    isEnabled: isReady,
  });
  const [duplicate, setDuplicate] = useState(null);
  const question = useMemo(() => (exam.data ? draftToQuestion(draft, exam.data) : null), [draft, exam.data]);
  const countIn = section => problemsIn(problems, section).length;
  const isValidIn = section => problemsIn(liveProblems, section).length === 0;

  function requestSave(options = {}) {
    editor.save(options, () => {
      const match = strongMatch(similar);
      if (match) setDuplicate({ match, options });
      return !match;
    });
  }

  const isComparing = railTab === 'similar' && similar.results.length > 0;
  const rail = (
    <EditorRail
      similar={similar}
      question={question}
      examCode={exam.data?.code}
      tab={railTab}
      onTab={setRailTab}
      helper={helper}
    />
  );

  return (
    <div className="editor-page">
      <Breadcrumbs
        providerSlug={providerSlug}
        examSlug={examSlug}
        examCode={exam.data?.code}
        current={isEditing ? 'edit' : 'new'}
      />
      <div className="editor-title-row">
        <h1>{isEditing ? `Edit question${existing.data ? ` #${existing.data.number}` : ''}` : 'Add a question'}</h1>
        {editor.isDirty && (
          <span className="chip chip-warning" role="status">
            Unsaved changes
          </span>
        )}
      </div>
      <p className="editor-intro">
        {isEditing
          ? 'Saving sends this question back to review until a maintainer verifies it.'
          : 'New questions are marked unverified until a maintainer reviews them.'}
      </p>
      {existing.data && <QuestionCheck questionId={existing.data.id} />}
      {existing.data?.previous && (
        <PreviousVersion question={existing.data} onRestored={() => window.location.reload()} />
      )}
      <Status
        isLoading={(exam.isLoading && !exam.data) || (existing.isLoading && !existing.data)}
        error={exam.error ?? existing.error}
      />
      {existing.data && !existing.data.can_edit && (
        <p className="message-error">
          You can only edit your own unverified questions, or questions of exams you maintain.
        </p>
      )}
      {isReady && (
        <form
          className="editor-form"
          onSubmit={event => {
            event.preventDefault();
            requestSave();
          }}
          onKeyDown={event => {
            if (event.key === 'Enter' && event.target.tagName === 'INPUT') event.preventDefault();
          }}
          noValidate
        >
          <div className={`editor-grid ${isComparing ? 'is-comparing' : ''}`}>
            <div className="editor-main">
              {errors.form && (
                <p className="message message-error" role="alert">
                  {errors.form}
                </p>
              )}
              <QuestionForm
                draft={draft}
                update={update}
                errors={errors}
                areas={areas}
                problems={problems}
                liveProblems={liveProblems}
              >
                <SectionCard
                  number={4}
                  title="Attach case study or scenario"
                  help={EDITOR_HELP.panel}
                  isOptional={draft.panelMode === 'none'}
                  isDone={draft.panelMode !== 'none' && isValidIn(4)}
                  problemCount={countIn(4)}
                >
                  <PanelPicker draft={draft} update={update} panels={exam.data.panels} errors={errors} />
                </SectionCard>
              </QuestionForm>
            </div>
            {isWide && (
              <aside className="editor-rail" aria-label="Similar questions and preview">
                {rail}
              </aside>
            )}
          </div>
          <EditorFooter
            problems={problems}
            isNarrow={!isWide}
            similar={similar}
            isSubmitting={editor.isSubmitting}
            isEditing={isEditing}
            canVerify={editor.canVerify}
            canSave={areas.length > 0}
            isDirty={editor.isDirty}
            returnUrl={editor.returnUrl}
            onCancel={() => setIsDiscarding(true)}
            onSaveUnverified={() => requestSave({ andUnverify: true })}
            onOpenRail={tab => {
              setRailTab(tab);
              setIsSheetOpen(true);
            }}
          />
        </form>
      )}
      {isSheetOpen && !isWide && (
        <Dialog
          title="Preview, similar questions and assistant"
          className="is-sheet"
          onClose={() => setIsSheetOpen(false)}
        >
          <div className="dialog-body">{rail}</div>
        </Dialog>
      )}
      {isDiscarding && (
        <ConfirmDialog
          title="Discard your changes?"
          message="Your edits to this question will be lost."
          confirmLabel="Discard"
          onConfirm={editor.leave}
          onClose={() => setIsDiscarding(false)}
        />
      )}
      {duplicate && (
        <DuplicateConfirm
          match={duplicate.match}
          examCode={exam.data?.code}
          onSave={() => editor.save(duplicate.options)}
          onClose={() => setDuplicate(null)}
        />
      )}
    </div>
  );
}
