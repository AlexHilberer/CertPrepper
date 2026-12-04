/** A labelled row of toggle chips (any of the chosen ones counts; none chosen lets everything through). */
export default function FilterChips({ label, options, chosen, onToggle }) {
  if (options.length === 0) return null;
  return (
    <div className="stats-filter-group" role="group" aria-label={label}>
      <span className="stats-filter-label">{label}</span>
      <div className="stats-filter-chips">
        {options.map(({ value, label: text, count }) => (
          <button
            key={value}
            type="button"
            className={`chip chip-tag stats-tag-button ${chosen.includes(value) ? 'is-active' : ''}`}
            aria-pressed={chosen.includes(value)}
            onClick={() => onToggle(value)}
          >
            {text} <span className="stats-filter-count">{count}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
