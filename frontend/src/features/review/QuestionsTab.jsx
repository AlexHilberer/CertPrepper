import { pluralize } from '../../shared/lib/format.js';
import { useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { summaryRows, verdictLabel, verdictTone } from '../../domain/check/checks.js';
import useAction from '../../shared/hooks/useAction.js';
import useFetch from '../../shared/hooks/useFetch.js';
import usePagedList from '../../shared/hooks/usePagedList.js';
import { useAuth } from '../../shared/session/auth.jsx';
import { optimistically } from '../../shared/lib/optimistic.js';
import Chip from '../../shared/ui/Chip.jsx';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import ListFooter from '../../shared/ui/ListFooter.jsx';
import Pagination from '../../shared/ui/Pagination.jsx';
import SearchSelect from '../../shared/ui/SearchSelect.jsx';
import Segmented from '../../shared/ui/Segmented.jsx';
import Status from '../../shared/ui/Status.jsx';
import BrowseFilters, { FilterField } from './BrowseFilters.jsx';
import {
  PAGE_SIZE,
  PRESETS,
  PROBLEM_LABELS,
  STATES,
  VERIFIER_STATES,
  browseRequest,
  emptyText,
  overviewRequest,
  presetOf,
  searchHint,
  verifierStateOf,
  visiblePresets,
} from './browse.js';
import HelpTip from '../../shared/ui/HelpTip.jsx';
import { REVIEW_HELP } from './reviewHelp.js';
import { leavesOpenList } from './problemNotices.js';
import ReviewQuestionItem from './ReviewQuestionItem.jsx';
import useCheckRun from './useCheckRun.js';
import useProblemActions from './useProblemActions.js';

const STOPPED = {
  done: 'Finished.',
  stalled: 'Nothing changed for a while, so this page stopped waiting. The checks may still be running; reload later.',
};

/**
 * Every question of the exams a person maintains in one list: pick an exam (or all), a preset (what needs
 * review, no area or reveal-only, retired, the verifier's findings, all), narrow it by search, area, type and check
 * result. Admins can also select questions to check; `onChanged(notice)` reports a change to the page.
 */
export default function QuestionsTab({ onChanged }) {
  const { user } = useAuth();
  const list = usePagedList({ load: params => api.browseQuestions(browseRequest(params)), pageSize: PAGE_SIZE });
  const { get, getAll, update, search, data } = list;
  const exam = get('exam');
  const preset = presetOf(get('preset'));
  const verifierState = verifierStateOf(get('preset'), get('check'));
  const problem = get('problem');
  const state = STATES.some(([id]) => id === get('state')) ? get('state') : 'open';
  const selected = { area: getAll('area'), type: getAll('type'), verdict: getAll('verdict') };
  const hint = searchHint(search.text, exam);
  const isNarrowed = Boolean(search.query || problem) || Object.values(selected).some(values => values.length > 0);

  const overview = useFetch(
    () => api.reviewOverview(overviewRequest({ get, getAll })),
    [exam, ...selected.area, '|', ...selected.type, '|', ...selected.verdict],
  );
  const summary = { data: overview.data?.checks ?? null };
  const areas = { data: overview.data?.areas ?? null };
  const counts = overview.data?.counts;
  const stateCounts = { data: overview.data?.verifier };
  const presets = visiblePresets(counts, summary.data, preset);
  const isCheckable = presets.some(item => item.needsCheck);
  const isVerifier = preset === 'verifier';
  const describe = PRESETS.find(item => item.id === preset).describe;
  const scopeKey = [
    exam,
    preset,
    verifierState,
    search.query,
    problem,
    state,
    ...selected.area,
    ...selected.type,
    ...selected.verdict,
  ].join('|');
  const reloadAll = () => {
    list.reload();
    overview.reload();
  };
  const check = useCheckRun({ scopeKey, onFinished: reloadAll });
  const [isAsking, setIsAsking] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(
    () =>
      Object.values(selected).some(values => values.length > 0) ||
      Boolean(problem) ||
      preset === 'problems' ||
      preset === 'verifier',
  );
  const allIds = (!list.isSwitching && data?.all_ids) || [];
  const isAllPicked = allIds.length > 0 && allIds.every(id => check.picked.has(id));
  const isCapped = !list.isSwitching && (data?.count ?? 0) > allIds.length;
  const isLoadingList = (list.isLoading && !data) || list.isSwitching;

  const changed = text => {
    onChanged(text);
    reloadAll();
  };
  const afterWrite = (question, text) => {
    onChanged(`Question #${question.number} of ${question.exam_code} ${text}.`);
  };
  const verify = useAction({ label: 'Verifying the question', success: 'Question verified.' }, async question => {
    const leaves = preset === 'unverified';
    await optimistically({
      apply: () => leaves && list.hide(question.id),
      revert: () => leaves && list.restore(question.id),
      save: () => api.verifyQuestion(question.id, question.version),
    });
    afterWrite(question, 'verified');
    if (!leaves) list.reload();
  });
  const unverify = useAction(
    { label: 'Setting the question to unverified', success: 'Question set to unverified.' },
    async question => {
      await api.unverifyQuestion(question.id, question.version);
      afterWrite(question, 'set to unverified');
      list.reload();
    },
  );
  const problemActions = useProblemActions(
    text => onChanged(text),
    (question, problemId) =>
      preset === 'problems' && state === 'open' && leavesOpenList(question, problemId)
        ? { apply: () => list.hide(question.id), revert: () => list.restore(question.id) }
        : null,
  );
  const leavesOnRetire = ['unverified', 'retired'].includes(preset);

  const submitSearch = event => {
    event.preventDefault();
    if (!hint) search.submit();
  };
  const activeFilterCount = Object.values(selected).filter(values => values.length > 0).length + (problem ? 1 : 0);
  const clearFilters = () => update({ area: [], type: [], verdict: [], problem: '' });
  const tabCount = item =>
    counts && !item.needsCheck ? counts[item.id] - (item.id === preset ? list.hiddenCount : 0) : null;
  const stateCount = item => stateCounts.data?.[item.id];

  return (
    <section className="questions-tab">
      <div className="browse-presets">
        <Segmented
          label="Show questions"
          value={preset}
          onChange={next =>
            update({ preset: next === 'unverified' ? '' : next, check: '', problem: '', state: '', verdict: [] })
          }
          options={presets.map(item => [
            item.id,
            tabCount(item) === null ? item.label : `${item.label} (${tabCount(item)})`,
          ])}
        />
      </div>
      <p className="hint">
        {describe}
        {preset === 'problems' && (
          <>
            <HelpTip label="No area">{REVIEW_HELP.noArea}</HelpTip>
            <HelpTip label="Reveal only">{REVIEW_HELP.revealOnly}</HelpTip>
          </>
        )}
        {isVerifier && <HelpTip label="the verifier">{REVIEW_HELP.verifier}</HelpTip>}
      </p>
      <div className="browse-narrow" role="group" aria-label="Narrow down">
        <form className="browse-search" role="search" onSubmit={submitSearch}>
          <input
            className="search"
            type="search"
            placeholder={exam ? 'Search the question text or number' : 'Search the text of all exams'}
            aria-label="Search the question text"
            value={search.text}
            onChange={event => search.setText(event.target.value)}
          />
          {!exam && <HelpTip label="searching all exams">{REVIEW_HELP.search}</HelpTip>}
        </form>
        <button
          type="button"
          className={`button button-secondary browse-filter-toggle ${filtersOpen ? 'is-open' : ''}`}
          aria-expanded={filtersOpen}
          aria-controls="browse-filter-panel"
          onClick={() => setFiltersOpen(open => !open)}
        >
          <Icon name="sliders" />
          Filters{activeFilterCount > 0 && <span className="filter-badge">{activeFilterCount}</span>}
        </button>
      </div>
      {filtersOpen && (
        <div id="browse-filter-panel" className="browse-filter-panel">
          <div className="filter-fields">
            <BrowseFilters
              areas={areas.data?.areas ?? []}
              selected={selected}
              onChange={(key, values) => update({ [key]: values })}
              showVerdicts={isCheckable && !(isVerifier && verifierState === 'ok')}
              counts={summary.data?.summary}
            />
            {isVerifier && (
              <FilterField label="Verifier state">
                <SearchSelect
                  label="Verifier state"
                  showLabel={false}
                  options={VERIFIER_STATES.map(item => ({
                    value: item.id,
                    label: item.label,
                    count: stateCount(item),
                  }))}
                  value={verifierState}
                  onChange={next => update({ preset: 'verifier', check: next === 'findings' ? '' : next, verdict: [] })}
                />
              </FilterField>
            )}
            {preset === 'problems' && (
              <>
                <FilterField label="Problem">
                  <SearchSelect
                    label="Problem"
                    showLabel={false}
                    allLabel="All problems"
                    options={Object.entries(PROBLEM_LABELS).map(([value, label]) => ({ value, label }))}
                    value={problem}
                    onChange={next => update({ problem: next })}
                  />
                </FilterField>
                <FilterField label="Show">
                  <SearchSelect
                    label="Show"
                    showLabel={false}
                    options={STATES.map(([value, label]) => ({ value, label }))}
                    value={state}
                    onChange={next => update({ state: next === 'open' ? '' : next })}
                  />
                </FilterField>
              </>
            )}
          </div>
          {isNarrowed && (
            <button type="button" className="button button-text" onClick={clearFilters}>
              Clear filters
            </button>
          )}
        </div>
      )}
      {hint && (
        <p className="hint" role="status">
          {hint}
        </p>
      )}
      {isVerifier && summary.data && (
        <>
          <p className="hint">
            {summary.data.checkable
              ? `Questions are checked against Microsoft Learn. ${summary.data.checked} checked, ${summary.data.pending} not checked yet.`
              : 'This provider has no documentation source yet, so its questions cannot be checked.'}
          </p>
          {summary.data.checkable && summaryRows(summary.data.summary).length > 0 && (
            <ul className="check-summary">
              {summaryRows(summary.data.summary).map(([verdict, count]) => (
                <li key={verdict}>
                  <Chip tone={verdictTone(verdict)}>{verdictLabel(verdict)}</Chip> {count}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      {check.run?.status === 'running' && (
        <p className="hint" role="status">
          Checking {check.run.queued} questions, {Math.min(check.run.key, check.run.queued)} done…
        </p>
      )}
      {check.run && check.run.status !== 'running' && (
        <p className="hint" role="status">
          {check.run.queued === 0 ? 'Nothing to check.' : STOPPED[check.run.status]}
        </p>
      )}
      <Status isLoading={isLoadingList} error={list.error} />
      {data && !list.isSwitching && (
        <div className="list-summary">
          <span role="status">
            {list.remaining === 0
              ? emptyText(preset, verifierState, isNarrowed)
              : pluralize(list.remaining, 'question')}
          </span>
          {list.remaining > 0 && <HelpTip label="actions on a question">{REVIEW_HELP.actions}</HelpTip>}
          {user.is_admin && allIds.length > 0 && (
            <span className="review-bulk">
              <label className="check-select-all">
                <input
                  type="checkbox"
                  checked={isAllPicked}
                  onChange={() => check.setPicked(isAllPicked ? new Set() : new Set(allIds))}
                />
                {isCapped ? `Select the first ${allIds.length}` : 'Select all'}
              </label>
              {isCapped && <HelpTip label="the selection limit">{REVIEW_HELP.selectCap}</HelpTip>}
              {check.picked.size > 0 && (
                <button
                  type="button"
                  className="button button-primary"
                  onClick={() => setIsAsking(true)}
                  disabled={check.start.isBusy || check.isRunning}
                  title={check.isRunning ? 'A check is already running.' : undefined}
                >
                  <Icon name="verify" />
                  Check selected ({check.picked.size})
                </button>
              )}
            </span>
          )}
          {list.remaining > 0 && (
            <Pagination page={list.page} pageCount={list.pageCount} onChange={next => update({ page: next })} />
          )}
        </div>
      )}
      <ul className={`review-list ${list.isLoading ? 'is-loading' : ''}`}>
        {list.items.map(result => (
          <ReviewQuestionItem
            key={result.id}
            result={result}
            isPicked={user.is_admin ? check.picked.has(result.id) : null}
            onPick={() => check.toggle(result.id)}
            problemActions={problemActions}
            onVerify={verify.run}
            onUnverify={unverify.run}
            onRestored={question => changed(`Question #${question.number} of ${question.exam_code} restored.`)}
            onRetireChange={question => {
              if (leavesOnRetire) list.hide(question.id);
              else list.reload();
              afterWrite(question, question.retired ? 'reactivated' : 'retired');
            }}
            onDeleting={question => list.hide(question.id)}
            onDeleteFailed={question => list.restore(question.id)}
            onDeleted={question => afterWrite(question, 'deleted')}
          />
        ))}
      </ul>
      {!list.isSwitching && list.remaining > 0 && (
        <ListFooter page={list.page} pageCount={list.pageCount} onChange={next => update({ page: next })} />
      )}
      {isAsking && (
        <ConfirmDialog
          title="Check questions?"
          message={`${check.picked.size} selected questions are sent to the model, about 3 at a time. This costs model time.`}
          confirmLabel="Start checking"
          onConfirm={check.start.run}
          onClose={() => setIsAsking(false)}
        />
      )}
    </section>
  );
}
