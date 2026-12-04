import PageSizeSelect from '../../shared/ui/PageSizeSelect.jsx';
import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import Breadcrumbs from '../../shared/ui/Breadcrumbs.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import Notice from '../../shared/ui/Notice.jsx';
import ExportDialog from '../../domain/exam/ExportDialog.jsx';
import useQuestionFlags from '../../domain/question/useQuestionFlags.jsx';
import { returnUrl } from '../../domain/question/returnUrl.js';
import PracticeOptions from './PracticeOptions.jsx';
import Pagination from '../../shared/ui/Pagination.jsx';
import QuestionCard from '../../domain/question/QuestionCard.jsx';
import Status from '../../shared/ui/Status.jsx';
import { FILTER_KEYS, filterGroups, knownSelection } from '../../domain/study/filterGroups.js';
import usePrimeOverview from '../../domain/study/usePrimeOverview.js';
import useStudy from '../../domain/study/useStudy.js';
import useClampedPage from '../../shared/hooks/useClampedPage.js';
import useFocusZone from '../../shared/hooks/useFocusZone.js';
import useFetch from '../../shared/hooks/useFetch.js';
import useIsStale from '../../shared/hooks/useIsStale.js';
import useRunnerParams from './useRunnerParams.js';
import { practiceScope } from '../../domain/study/scope.js';
import { withId, withoutId } from '../../shared/lib/optimistic.js';
import { useNotify } from '../../shared/session/notify.jsx';
import { useAuth } from '../../shared/session/auth.jsx';
import { PAGE_SIZES, pageCountOf } from '../../shared/lib/pagination.js';
import { fromStoredResponse, shuffleQuestion, toStoredResponse } from '../../domain/question/shuffleOptions.js';
import Icon from '../../shared/ui/Icon.jsx';
import BackToExam from './BackToExam.jsx';

export default function ExamRunner() {
  const { providerSlug, examSlug } = useParams();
  const location = useLocation();
  const {
    page,
    pageSize,
    filters: urlFilters,
    isVerifiedOnly,
    isOwnUnverified,
    retired,
    random,
    mix,
    focus,
    question: onlyQuestion,
    goTo,
    preferences,
  } = useRunnerParams();
  const banners = useNotify();
  useFocusZone();
  const { savePreferences } = useAuth();
  const scope = practiceScope({ isVerifiedOnly, isOwnUnverified });
  const savedAnswers = useRef({});
  const [hidden, setHidden] = useState(() => new Set());
  const [isRevealedByDefault, setIsRevealedByDefault] = useState(preferences.reveal_solutions);
  const [isExportOpen, setIsExportOpen] = useState(false);
  usePrimeOverview(examSlug, { parts: ['exam', 'study'], examVerifiedOnly: scope });
  const exam = useFetch(() => api.exam(examSlug, { verifiedOnly: scope }), [examSlug, scope]);
  const studied = useStudy(examSlug);
  const groups = exam.data && studied.study ? filterGroups(exam.data, studied.study) : null;
  const emptyFilters = Object.fromEntries(FILTER_KEYS.map(key => [key, []]));
  const filters = groups ? { ...emptyFilters, ...knownSelection(groups, urlFilters) } : urlFilters;
  // The order and mixing the person left on come back, with the same seeds, when they return to practice.
  useEffect(() => {
    const wanted = {};
    if (preferences.random_practice && !random) wanted.random = preferences.random_practice;
    if (preferences.mix_practice && !mix) wanted.mix = preferences.mix_practice;
    if (Object.keys(wanted).length > 0) goTo({ ...wanted, focus }, { replace: true, scroll: false });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const queryKey = JSON.stringify([examSlug, page, pageSize, filters, scope, retired, random, onlyQuestion]);
  const questions = useFetch(
    () =>
      onlyQuestion === null
        ? api.questions(examSlug, page, pageSize, filters, scope, retired, random)
        : api.questions(examSlug, 1, 1, { ...emptyFilters, includeHidden: true }, false, 'show', '', {
            only: [onlyQuestion],
          }),
    [queryKey],
  );
  const isSwitching = useIsStale(questions.data, queryKey);
  const isRestoring = preferences.track_practice;
  const answers = useFetch(
    () => (isRestoring ? api.progressAnswers(examSlug) : Promise.resolve({})),
    [examSlug, isRestoring],
  );
  if (answers.data) savedAnswers.current = { ...answers.data, ...savedAnswers.current };
  const flags = useQuestionFlags(examSlug);
  useEffect(() => setHidden(new Set()), [questions.data]);
  const total = Math.max(0, (questions.data?.count ?? 0) - hidden.size);
  const pageCount = pageCountOf(total, pageSize);
  const firstShown = total ? (page - 1) * pageSize + 1 : 0;
  const lastShown = Math.min(page * pageSize, total);

  useEffect(() => {
    if (groups && JSON.stringify(filters) !== JSON.stringify(urlFilters))
      goTo({ filters }, { replace: true, scroll: false });
  }, [exam.data, Boolean(studied.study), JSON.stringify(urlFilters)]);

  useClampedPage({
    page,
    pageCount,
    isLoaded: Boolean(questions.data) && !isSwitching,
    goTo: nextPage => goTo({ page: nextPage }, { replace: true, scroll: false }),
  });

  const isListShown = Boolean(questions.data && !isSwitching && (answers.data || answers.error));
  useEffect(() => {
    if (focus === null || !isListShown || questions.isLoading) return;
    const card = document.getElementById(`question-${focus}`);
    if (card) {
      // Workaround: the cards above settle while the saved answers show, so the card is aligned again until the person scrolls.
      const clearance = (document.querySelector('.app-bar')?.offsetHeight ?? 0) + 16;
      const align = () => window.scrollTo({ top: card.getBoundingClientRect().top + window.scrollY - clearance });
      align();
      const timers = [300, 900].map(delay => setTimeout(align, delay));
      const stop = () => timers.forEach(clearTimeout);
      window.addEventListener('wheel', stop, { once: true, passive: true });
      window.addEventListener('touchstart', stop, { once: true, passive: true });
      card.classList.add('is-focused');
      setTimeout(() => card.classList.remove('is-focused'), 2500);
    }
    goTo({}, { replace: true, scroll: false });
  }, [focus, isListShown, questions.isLoading]);

  function saveProgress(question, result, response) {
    const stored = toStoredResponse(question, response);
    savedAnswers.current[question.number] = stored;
    api
      .saveProgress(examSlug, question.number, result, stored)
      .catch(() =>
        banners.show({ id: 'progress-not-saved', tone: 'error', text: 'Your progress could not be saved.' }),
      );
  }

  const pagination = <Pagination page={page} pageCount={pageCount} onChange={nextPage => goTo({ page: nextPage })} />;

  return (
    <>
      <Breadcrumbs providerSlug={providerSlug} examSlug={examSlug} examCode={exam.data?.code} current="questions" />
      <Notice />
      <Status fetch={exam} />
      {exam.data && (
        <section className="exam-header">
          <div>
            <span className="exam-code">{exam.data.code}</span>
            <PageTitle to={`/${providerSlug}/${examSlug}`}>{exam.data.title}</PageTitle>
          </div>
        </section>
      )}
      {onlyQuestion !== null && (
        <p className="message">
          Showing question {onlyQuestion} only.{' '}
          <button type="button" className="button button-text" onClick={() => goTo({ question: null, page: 1 })}>
            Show all questions
          </button>
        </p>
      )}
      <div className="runner-controls">
        <div className="toolbar">
          <label className="field">
            Questions per page
            <PageSizeSelect sizes={PAGE_SIZES} value={pageSize} onChange={size => goTo({ page: 1, size })} />
          </label>
          <PracticeOptions
            groups={groups}
            filters={filters}
            retired={retired}
            retiredCount={exam.data?.retired_count ?? 0}
            isVerifiedOnly={isVerifiedOnly}
            isOwnUnverified={isOwnUnverified}
            isRevealed={isRevealedByDefault}
            random={random}
            mix={mix}
            onChange={changes => goTo({ page: 1, ...changes })}
            onRemember={(key, value) => savePreferences({ [key]: value }).catch(() => {})}
            onRevealChange={setIsRevealedByDefault}
            showNumber={preferences.show_number_practice}
            onNumberChange={checked => savePreferences({ show_number_practice: checked }).catch(() => {})}
          />
          <button type="button" className="button button-text toolbar-export" onClick={() => setIsExportOpen(true)}>
            <Icon name="download" />
            Export PDF
          </button>
        </div>
        {questions.data && !isSwitching && (
          <div className="list-summary">
            <span>
              Page {page} of {pageCount} · Questions {firstShown}–{lastShown} of {total}
            </span>
            {pagination}
          </div>
        )}
      </div>
      {flags.dialog}
      {onlyQuestion !== null && (
        <Link to={`/${providerSlug}/${examSlug}/statistics`} className="button button-secondary runner-back">
          <Icon name="arrow-left" />
          Back to statistics
        </Link>
      )}
      <BackToExam to={`/${providerSlug}/${examSlug}`} />
      {isExportOpen && exam.data && <ExportDialog exam={exam.data} onClose={() => setIsExportOpen(false)} />}
      <Status isLoading={(questions.isLoading && !questions.data) || isSwitching} error={questions.error} />
      <Status isLoading={answers.isLoading && !isListShown} error={answers.error} />
      {isListShown && (
        <div className={`question-list ${questions.isLoading ? 'is-loading' : ''}`}>
          {questions.data.results
            .filter(source => !hidden.has(source.id))
            .map(source => {
              const question = mix ? shuffleQuestion(source, mix) : source;
              return (
                <QuestionCard
                  key={`${question.id}:${mix}`}
                  question={question}
                  initialResponse={fromStoredResponse(question, savedAnswers.current[question.number])}
                  isRevealedByDefault={isRevealedByDefault}
                  showNumber={preferences.show_number_practice}
                  editUrl={`/${providerSlug}/${examSlug}/questions/${question.id}/edit`}
                  returnTo={returnUrl(location, question.number)}
                  onDeleting={() => setHidden(previous => withId(previous, question.id))}
                  onDeleteFailed={() => setHidden(previous => withoutId(previous, question.id))}
                  onDeleted={() => {
                    exam.reload();
                    questions.reload();
                  }}
                  onHide={async () => {
                    setHidden(previous => withId(previous, question.id));
                    try {
                      await studied.setHidden(question.number, true);
                    } catch (error) {
                      setHidden(previous => withoutId(previous, question.id));
                      throw error;
                    }
                    exam.reload();
                    questions.reload();
                  }}
                  onChecked={preferences.track_practice ? saveProgress : undefined}
                  {...flags.cardProps(question)}
                  study={studied.forQuestion(question.number) ?? undefined}
                />
              );
            })}
          <div className="list-summary list-summary-bottom">
            <button
              type="button"
              className="button button-text"
              onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
            >
              <Icon name="arrow-up" />
              Back to top
            </button>
            {pagination}
          </div>
        </div>
      )}
    </>
  );
}
