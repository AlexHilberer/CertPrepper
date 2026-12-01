import HelpTip from '../../shared/ui/HelpTip.jsx';
import { IMPORT_HELP } from './importHelp.js';
import { useEffect, useRef, useState } from 'react';
import { analytics } from '../../shared/lib/usageEvents.js';
import { Link } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import { useAuth } from '../../shared/session/auth.jsx';
import useAction from '../../shared/hooks/useAction.js';
import useClampedPage from '../../shared/hooks/useClampedPage.js';
import useFetch from '../../shared/hooks/useFetch.js';
import useIsStale from '../../shared/hooks/useIsStale.js';
import useUrlParams from '../../shared/hooks/useUrlParams.js';
import TaskProgress from './TaskProgress.jsx';
import {
  applyBulk,
  applyCategory,
  applyDecision,
  belongsToFilter,
  bulkDecision,
  canCommit,
  commitLabel,
  FILTERS,
  filterCounts,
  firstFilterWithItems,
  needsApproval,
  PAGE_SIZES,
  shownItem,
} from './importStatus.js';
import { optimistically } from '../../shared/lib/optimistic.js';
import { TYPE_LABELS } from '../../domain/question/questionTypes.js';
import { pageCountOf, parsePage, parsePageSize } from '../../shared/lib/pagination.js';
import PageSizeSelect from '../../shared/ui/PageSizeSelect.jsx';
import Pagination from '../../shared/ui/Pagination.jsx';
import Status from '../../shared/ui/Status.jsx';
import Tabs, { tabPanelProps } from '../../shared/ui/Tabs.jsx';
import CandidateCard from './CandidateCard.jsx';
import CandidateEditDialog from './CandidateEditDialog.jsx';
import ExamChangeDialog from './ExamChangeDialog.jsx';
import Icon from '../../shared/ui/Icon.jsx';

const SEARCH_DELAY_MS = 350;

/** Step 4: decide per question, then add the accepted ones. */
export default function ImportReview({ job, reloadJob, onDelete }) {
  const { user, refreshUser } = useAuth();
  const { searchParams, update, search } = useUrlParams({ searchDelay: SEARCH_DELAY_MS });
  const filter = FILTERS.find(item => item.id === searchParams.get('filter'))?.id ?? firstFilterWithItems(job.counts);
  const page = parsePage(searchParams.get('page'));
  const type = Object.hasOwn(TYPE_LABELS, searchParams.get('type')) ? searchParams.get('type') : '';
  const query = searchParams.get('q') ?? '';
  const pageSize = parsePageSize(searchParams.get('size'));
  const items = useFetch(
    () => api.importItems(job.id, { filter, page, pageSize, type, q: query }),
    [job.id, filter, page, pageSize, type, query],
  );
  const isSwitching = useIsStale(items.data, [job.id, filter, page, pageSize, type, query].join('|'));
  const exam = useFetch(() => (job.exam ? api.exam(job.exam) : Promise.resolve(null)), [job.exam]);
  const [editing, setEditing] = useState(null);
  const [isChangingExam, setIsChangingExam] = useState(false);
  const [isCommitRequested, setIsCommitRequested] = useState(false);
  const [jobCounts, setJobCounts] = useState(job.counts);
  const [decisions, setDecisions] = useState({});
  const [areaChanges, setAreaChanges] = useState({});
  const [unsaved, setUnsaved] = useState(0);
  const wasBulk = useRef(false);
  useEffect(() => setJobCounts(job.counts), [job.counts]);
  useEffect(() => {
    setDecisions({});
    setAreaChanges({});
  }, [items.data]);
  useEffect(() => {
    if (wasBulk.current && !job.stage) items.reload();
    wasBulk.current = Boolean(job.stage);
  }, [job.stage]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setIsCommitRequested(false), [job.updated_at]);
  const areas = exam.data
    ? exam.data.areas.filter(area => area.id !== 'none')
    : (job.new_exam?.areas ?? []).map((name, position) => ({ id: position + 1, name }));
  const counts = filterCounts(jobCounts);
  const pageCount = pageCountOf(items.data?.count, pageSize);
  const isDone = job.status === 'done';
  const examCode = job.exam ?? job.new_exam?.code;
  const show = (nextFilter, nextPage = 1) => {
    update({ filter: nextFilter, page: nextPage });
    reloadJob();
  };
  const changed = () => {
    reloadJob();
    items.reload();
  };
  const decide = useAction({ label: 'Updating the question' }, async (item, decision) => {
    const shown = { ...item, decision: decisions[item.index] ?? item.decision };
    setDecisions(previous => ({ ...previous, [item.index]: decision }));
    setJobCounts(previous => applyDecision(previous, shown, decision));
    setUnsaved(count => count + 1);
    try {
      await api.decideImportItem(job.id, item.index, decision);
      if (isDone) reloadJob(); // restoring from a finished job reopens the review
    } catch (failure) {
      setDecisions(previous => ({ ...previous, [item.index]: shown.decision }));
      setJobCounts(previous => applyDecision(previous, { ...shown, decision }, shown.decision));
      throw failure;
    } finally {
      setUnsaved(count => count - 1);
    }
  });
  const changeArea = useAction({ label: 'Changing the area' }, async (item, areaId) => {
    const forget = () =>
      setAreaChanges(previous => {
        const { [item.index]: _, ...rest } = previous;
        return rest;
      });
    const answer = await optimistically({
      apply: () => setAreaChanges(previous => ({ ...previous, [item.index]: { areaId } })),
      revert: forget,
      save: () => api.editImportItem(job.id, item.index, { ...item.draft, area_id: areaId }),
    });
    setAreaChanges(previous => ({
      ...previous,
      [item.index]: { areaId, category: answer.category, errors: answer.errors },
    }));
    setJobCounts(previous => applyCategory(previous, item, answer.category));
  });
  const bulk = useAction(
    {
      label: 'Updating the questions',
      success: 'Updating in the background. You can keep reviewing or leave this page.',
    },
    async operation => {
      const shownNow = (items.data?.results ?? []).map(server =>
        shownItem(server, decisions[server.index], areaChanges[server.index]),
      );
      const changes = Object.fromEntries(
        shownNow
          .map(item => [item.index, bulkDecision(item, operation, items.data.thresholds)])
          .filter(([, decision]) => decision),
      );
      setDecisions(previous => ({ ...previous, ...changes }));
      try {
        const { queued } = await api.bulkImport(job.id, operation);
        setJobCounts(previous => applyBulk(previous, operation, queued));
      } catch (failure) {
        setDecisions(previous => Object.fromEntries(Object.entries(previous).filter(([index]) => !(index in changes))));
        throw failure;
      }
      reloadJob();
    },
  );
  const commit = useAction(
    {
      label: 'Adding the questions',
      success: 'Adding started. You can leave this page; it carries on in the background.',
    },
    async () => {
      await api.commitImport(job.id);
      setIsCommitRequested(true);
      analytics.trackEvent('import_committed', { accepted: jobCounts.accepted ?? 0 });
      refreshUser();
      changed();
    },
  );
  const isBlockedByApproval = needsApproval(job) && !user.is_admin;
  // a candidate that was decided or moved to another category here leaves the tab it was listed in at once
  const visible = (isSwitching ? [] : (items.data?.results ?? []))
    .map(server => shownItem(server, decisions[server.index], areaChanges[server.index]))
    .filter(item => (!decisions[item.index] && !areaChanges[item.index]) || belongsToFilter(item, filter));
  useEffect(() => {
    if (items.data?.results.length > 0 && visible.length === 0 && unsaved === 0 && !isSwitching) items.reload();
  }, [visible.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const deleteButton = onDelete && (
    <button type="button" className="button button-text commit-delete" onClick={onDelete}>
      <Icon name="trash" />
      Delete this import
    </button>
  );
  const isBulkRunning = job.status === 'review' && Boolean(job.stage);
  const isWorking = commit.isBusy || isCommitRequested;
  const busy = isWorking || unsaved > 0 || bulk.isBusy || isBulkRunning;

  useClampedPage({
    page,
    pageCount,
    isLoaded: Boolean(items.data) && !isSwitching,
    goTo: next => update({ filter, page: next }, { replace: true }),
  });

  return (
    <div className="import-review">
      {(isBulkRunning || bulk.isBusy) && (
        <TaskProgress
          title="Updating the decisions"
          done={job.progress?.done ?? 0}
          total={job.progress?.total ?? 0}
          note="This carries on in the background; you can keep reviewing or leave this page."
        />
      )}
      {(commit.isBusy || isCommitRequested) && (
        <TaskProgress
          title="Adding the questions"
          note="A worker is starting. This can take a minute; you can leave this page, it carries on in the background."
        />
      )}
      <p className="hint">
        Look at each question, then add the ones to keep.
        <HelpTip label="reviewing questions">{IMPORT_HELP.review}</HelpTip>
      </p>
      <Tabs
        idPrefix="import"
        label="Filter the questions"
        tabs={FILTERS.map(item => ({ id: item.id, label: `${item.label} (${counts[item.id]})` }))}
        activeId={filter}
        onChange={id => show(id)}
      />
      <div className="import-filters toolbar" role="search">
        <label className="field-inline">
          <span className="visually-hidden">Question type</span>
          <select value={type} onChange={event => update({ type: event.target.value })} aria-label="Question type">
            <option value="">All types</option>
            {Object.entries(TYPE_LABELS).map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <input
          type="search"
          value={search.text}
          onChange={event => search.setText(event.target.value)}
          placeholder="Search the question text"
          aria-label="Search the question text"
        />
        <label className="field-inline">
          <span className="hint">Per page</span>
          <PageSizeSelect
            sizes={PAGE_SIZES}
            value={pageSize}
            onChange={size => update({ size })}
            aria-label="Questions per page"
          />
        </label>
      </div>
      <div {...tabPanelProps('import', filter)}>
        {!isDone && (
          <div className="toolbar">
            {counts.clean > 0 && (
              <button type="button" className="button" disabled={busy} onClick={() => bulk.run('accept_clean')}>
                <Icon name="check" />
                Add all clean ({counts.clean})
              </button>
            )}
            {user.is_admin && (
              <button
                type="button"
                className="button button-text"
                disabled={busy}
                onClick={() => setIsChangingExam(true)}
              >
                <Icon name="swap" />
                Change exam or provider
              </button>
            )}
          </div>
        )}
        {job.error && (
          <p className="message message-error" role="alert">
            {job.error}
          </p>
        )}

        <Status isLoading={(items.isLoading && !items.data) || isSwitching} error={items.error} />
        {!isSwitching && items.data?.count === 0 && <p className="message">Nothing here.</p>}
        <div className={`question-list ${items.isLoading ? 'is-loading' : ''}`}>
          {visible.map(item => (
            <CandidateCard
              key={item.index}
              jobId={job.id}
              item={item}
              thresholds={items.data.thresholds}
              isBusy={isWorking || (isDone && !item.check)}
              areas={areas}
              onDecide={decide.run}
              onEdit={setEditing}
              onAreaChange={changeArea.run}
            />
          ))}
        </div>
        {!isSwitching && items.data?.count > 0 && (
          <Pagination
            page={page}
            pageCount={pageCount}
            onChange={next => {
              show(filter, next);
              window.scrollTo({ top: 0, behavior: 'smooth' });
            }}
          />
        )}
      </div>
      {editing && (
        <CandidateEditDialog
          job={job}
          item={editing}
          areas={areas}
          onSaved={changed}
          onClose={() => setEditing(null)}
        />
      )}
      {isChangingExam && <ExamChangeDialog job={job} onSaved={changed} onClose={() => setIsChangingExam(false)} />}
      <div className="import-commit-bar">
        {isDone ? (
          <>
            <p>
              Done: {jobCounts.added ?? 0} questions were added as unverified.{' '}
              <Link to={`/review?exam=${job.exam}`}>Open the questions to verify</Link>
            </p>
            {deleteButton}
          </>
        ) : (
          <>
            {(jobCounts.added ?? 0) > 0 && (
              <p className="hint">
                {jobCounts.added} added so far. <Link to={`/review?exam=${job.exam}`}>Open them to verify</Link>
              </p>
            )}
            {deleteButton}
            <button
              type="button"
              className="button button-primary"
              disabled={busy || !canCommit(jobCounts) || isBlockedByApproval}
              onClick={commit.run}
            >
              {commit.isBusy || isCommitRequested ? 'Adding…' : commitLabel(jobCounts, examCode)}
            </button>
            {isBlockedByApproval && (
              <span className="hint">
                An admin has to approve the new exam {examCode}
                {job.new_exam?.provider_name ? ` and the new provider ${job.new_exam.provider_name}` : ''}; ask one to
                open this import.
              </span>
            )}
            {needsApproval(job) && user.is_admin && (
              <span className="hint">
                This creates the exam {examCode}
                {job.new_exam?.provider_name ? ` and the new provider ${job.new_exam.provider_name}` : ''} with the
                areas from the file.
              </span>
            )}
          </>
        )}
      </div>
    </div>
  );
}
