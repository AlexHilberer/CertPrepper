import { pluralize } from '../../shared/lib/format.js';
import FilterMenu from '../../domain/study/FilterMenu.jsx';
import StudyOptions from '../../domain/study/StudyOptions.jsx';
import { filterGroups, knownSelection } from '../../domain/study/filterGroups.js';

export function activeFilters(groups, selected) {
  return Object.fromEntries(Object.entries(knownSelection(groups, selected)).filter(([, values]) => values.length));
}

/** The scope screen: nothing is requested here; Start asks for the matching cards and the page shows a spinner then. */
export default function CardSetup({ exam, study, selected, onSelect, onStart, available, notice }) {
  const groups = filterGroups(exam, study);
  const filters = activeFilters(groups, selected);
  const hasFilters = Object.keys(filters).length > 0;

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
      {notice && <p className="message">{notice}</p>}
      <p className="hint">{hasFilters ? '\u00a0' : pluralize(available, 'card')}</p>
      <button type="button" className="button button-primary" onClick={() => onStart(filters)}>
        Start
      </button>
    </section>
  );
}
