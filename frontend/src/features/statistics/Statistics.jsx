import { pluralize } from '../../shared/lib/format.js';
import { useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { loadAllQuestions } from '../../domain/study/loadQuestions.js';
import usePrimeOverview from '../../domain/study/usePrimeOverview.js';
import useStudy from '../../domain/study/useStudy.js';
import Breadcrumbs from '../../shared/ui/Breadcrumbs.jsx';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import QuestionPanel from '../../domain/question/QuestionPanel.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import Status from '../../shared/ui/Status.jsx';
import Disclosure from './Disclosure.jsx';
import ExamHistory from './ExamHistory.jsx';
import HiddenQuestions from './HiddenQuestions.jsx';
import KnowledgeBoxes from './KnowledgeBoxes.jsx';
import ModeTiles from './ModeTiles.jsx';
import MarkManager from './MarkManager.jsx';
import PracticeProgress from './PracticeProgress.jsx';
import QuestionTable from './QuestionTable.jsx';
import TagManager from './TagManager.jsx';
import TagQuestions from './TagQuestions.jsx';

const MODE_NAMES = [
  ['practice', 'practice'],
  ['exam', 'exams'],
  ['cards', 'index cards'],
];

export default function Statistics() {
  const { providerSlug, examSlug } = useParams();
  usePrimeOverview(examSlug, { size: 1, verifiedOnly: false, examVerifiedOnly: true });
  const exam = useFetch(() => api.exam(examSlug, { verifiedOnly: true }), [examSlug]);
  const [searchParams, setSearchParams] = useSearchParams();
  const openTag = searchParams.get('tag');
  // The question texts load when a part that shows them is opened, not with the page.
  const [wantsQuestions, setWantsQuestions] = useState(Boolean(openTag));
  const questions = useFetch(
    () =>
      wantsQuestions
        ? loadAllQuestions(examSlug, { includeHidden: true }, { verifiedOnly: false })
        : Promise.resolve(null),
    [examSlug, wantsQuestions],
  );
  const progress = useFetch(() => api.progress(examSlug, { size: 1, verifiedOnly: false }), [examSlug]);
  const { study, error, reload, renameTag, deleteTag, forQuestion, setHidden } = useStudy(examSlug);
  const [request, setRequest] = useState(null);
  const [viewing, setViewing] = useState(null);
  const hasData = exam.data && progress.data && study;
  const withQuestions = render => (questions.data ? render(questions.data) : <Status fetch={questions} />);
  const unrecorded = study ? MODE_NAMES.filter(([mode]) => !study.tracking[mode]).map(([, name]) => name) : [];

  const removeResults = (title, message, confirmLabel, selection) =>
    setRequest({
      title,
      message,
      confirmLabel,
      run: async () => {
        await api.deleteStudyResults(examSlug, selection);
        reload();
      },
    });

  return (
    <div className="statistics-page">
      <Breadcrumbs providerSlug={providerSlug} examSlug={examSlug} examCode={exam.data?.code} current="statistics" />
      <PageTitle to={`/${providerSlug}/${examSlug}`}>
        Statistics{exam.data?.title ? `: ${exam.data.title}` : ''}
      </PageTitle>
      <Status fetch={exam} />
      <Status isLoading={!study && !error} error={null} />
      <Status fetch={progress} />
      {hasData && (
        <>
          {unrecorded.length > 0 && (
            <p className="message">
              New results are not recorded for {unrecorded.join(', ')} because remembering is turned off in Settings.
              Existing records are still shown and can be deleted.
            </p>
          )}
          <ModeTiles study={study} onDelete={removeResults} />
          <KnowledgeBoxes study={study} questionCount={progress.data.total} />
          <PracticeProgress examSlug={examSlug} progress={progress} />
          <ExamHistory examSlug={examSlug} />
          <Disclosure icon="chart" title="Questions, weakest first" onOpen={() => setWantsQuestions(true)}>
            {withQuestions(list => (
              <QuestionTable questions={list} study={study} onView={setViewing} onDelete={removeResults} />
            ))}
          </Disclosure>
          {study.hidden.length > 0 && (
            <Disclosure
              icon="eye-off"
              title="Hidden questions"
              summary={String(study.hidden.length)}
              onOpen={() => setWantsQuestions(true)}
            >
              {withQuestions(list => (
                <HiddenQuestions
                  questions={list}
                  study={study}
                  onView={setViewing}
                  onRestore={number => setHidden(number, false)}
                />
              ))}
            </Disclosure>
          )}
          <MarkManager
            study={study}
            onRemove={(mode, label, count) =>
              setRequest({
                title: 'Remove difficult marks?',
                message: `${label.toLowerCase()}: ${pluralize(count, 'mark', ['is', 'are'])} removed. Your results and tags stay.`,
                confirmLabel: 'Remove marks',
                run: async () => {
                  await api.deleteStudyMarks(examSlug, mode);
                  reload();
                },
              })
            }
          />
          <TagManager
            study={study}
            selected={openTag}
            onOpen={name => {
              setWantsQuestions(true);
              setSearchParams({ tag: name });
            }}
            onRename={renameTag}
            onDelete={deleteTag}
          />
          {openTag && Object.hasOwn(study.tags, openTag) && !questions.data && <Status fetch={questions} />}
          {openTag && Object.hasOwn(study.tags, openTag) && questions.data && (
            <TagQuestions
              key={openTag}
              name={openTag}
              questions={questions.data}
              study={study}
              forQuestion={forQuestion}
              examUrl={`/${providerSlug}/${examSlug}`}
              onView={setViewing}
              onClose={() => setSearchParams({})}
            />
          )}
        </>
      )}
      {viewing && (
        <QuestionPanel
          question={viewing}
          title={`Question ${viewing.number}`}
          isRevealed={false}
          note={question => forQuestion(question.number)?.note}
          onClose={() => setViewing(null)}
        />
      )}
      {request && (
        <ConfirmDialog
          title={request.title}
          message={request.message}
          confirmLabel={request.confirmLabel}
          onConfirm={request.run}
          onClose={() => setRequest(null)}
        />
      )}
    </div>
  );
}
