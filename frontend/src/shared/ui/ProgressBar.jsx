import { percentOf } from '../lib/format.js';

/** A progress bar; without a `total` it moves back and forth because the amount of work is not known. */
export default function ProgressBar({ done = 0, total, label }) {
  const isKnown = total > 0;
  const percent = Math.min(100, percentOf(done, total));
  return (
    <div
      className={`progress-bar ${isKnown ? '' : 'is-indeterminate'}`}
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={isKnown ? total : undefined}
      aria-valuenow={isKnown ? done : undefined}
    >
      <span style={isKnown ? { width: `${percent}%` } : undefined} />
    </div>
  );
}
