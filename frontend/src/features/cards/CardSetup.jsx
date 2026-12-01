import { pluralize } from '../../shared/lib/format.js';
import { loadNumbers } from '../../domain/study/questionPool.js';
import FilterMenu from '../../domain/study/FilterMenu.jsx';
import StudyOptions from '../../domain/study/StudyOptions.jsx';
import { filterGroups, knownSelection } from '../../domain/study/filterGroups.js';
import Status from '../../shared/ui/Status.jsx';
import useFetch from '../../shared/hooks/useFetch.js';

export function activeFilters(groups, selected) {
  return Object.fromEntries(Object.entries(knownSelection(groups, selected)).filter(([, values]) => values.length));
}

export default function CardSetup({ exam, study, selected, onSelect, onStart, isLoading, includeUnverified }) {
  const groups = filterGroups(exam, study);
  const filters = activeFilters(groups, selected);
  const matching = useFetch(
    () => loadNumbers(exam.slug, filters, { verifiedOnly: !includeUnverified }),
    [exam.slug, JSON.stringify(filters), includeUnverified],
  );
  const count = matching.data?.length;

  return (
    <section className="exam-panel cards-setup">
      <p>Index cards show one question at a time. The ones you know less well come back more often.</p>
      {!study.tracking.cards && (
        <p className="message">
          Remembering index cards is turned off in Settings, so nothing is remembered from this session.
        </p>
      )}
      {groups.length > 0 && <FilterMenu groups={groups} selected={selected} onChange={onSelect} />}
      <StudyOptions mode="cards" />
      <Status error={matching.error} />
      <p className="hint">{count === undefined ? '\u00a0' : pluralize(count, 'card', ['matches', 'match'])}</p>
      <Status isLoading={isLoading} />
      <button
        type="button"
        className="button button-primary"
        disabled={!count || matching.isLoading || isLoading}
        onClick={() => onStart(filters, matching.data)}
      >
        Start
      </button>
    </section>
  );
}
