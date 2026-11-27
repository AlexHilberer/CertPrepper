import { useEffect, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { loadAllQuestions } from '../../domain/study/loadQuestions.js';
import useStudy from '../../domain/study/useStudy.js';
import Breadcrumbs from '../../shared/ui/Breadcrumbs.jsx';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import Status from '../../shared/ui/Status.jsx';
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
  // Placed first so the reads below find their answers on the way from this one request.
  useEffect(() => {
    api.examOverview(examSlug, { size: 1, verifiedOnly: false, examVerifiedOnly: true }).catch(() => {});
  }, [examSlug]);
  const exam = useFetch(() => api.exam(examSlug, { verifiedOnly: true }), [examSlug]);
  const questions = useFetch(
    () => loadAllQuestions(examSlug, { includeHidden: true }, { verifiedOnly: false }),
    [examSlug],
  );
  const progress = useFetch(() => api.progress(examSlug, { size: 1, verifiedOnly: false }), [examSlug]);
  const { study, error, reload, renameTag, deleteTag, forQuestion, setHidden } = useStudy(examSlug);
  const [searchParams, setSearchParams] = useSearchParams();
  const openTag = searchParams.get('tag');
  const [request, setRequest] = useState(null);
  const hasData = exam.data && questions.data && progress.data && study;
  const unrecorded = study ? MODE_NAMES.filter(([mode]) => !study.tracking[mode]).map(([, name]) => name) : [];

  useEffect(() => {
    document.title = 'Statistics';
  }, []);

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
      <Status fetch={questions} />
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
          <KnowledgeBoxes study={study} questionCount={questions.data.length - study.hidden.length} />
          <PracticeProgress examSlug={examSlug} progress={progress} />
          <ExamHistory examSlug={examSlug} />
          <QuestionTable questions={questions.data} study={study} onDelete={removeResults} />
          <HiddenQuestions questions={questions.data} study={study} onRestore={number => setHidden(number, false)} />
          <MarkManager
            study={study}
            onRemove={(mode, label, count) =>
              setRequest({
                title: 'Remove difficult marks?',
                message: `${label.toLowerCase()}: ${count} ${count === 1 ? 'mark is' : 'marks are'} removed. Your results and tags stay.`,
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
            onOpen={name => setSearchParams({ tag: name })}
            onRename={renameTag}
            onDelete={deleteTag}
          />
          {openTag && Object.hasOwn(study.tags, openTag) && (
            <TagQuestions
              key={openTag}
              name={openTag}
              questions={questions.data}
              study={study}
              forQuestion={forQuestion}
              examUrl={`/${providerSlug}/${examSlug}`}
              onClose={() => setSearchParams({})}
            />
          )}
        </>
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
