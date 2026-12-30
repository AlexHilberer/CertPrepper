const MONTH_FORMAT = { month: 'short', year: 'numeric', timeZone: 'UTC' };

/** `2026-03` as "Mar 2026". */
export function monthLabel(month) {
  const date = new Date(`${month}-01T00:00:00Z`);
  return Number.isNaN(date.getTime()) ? month : date.toLocaleDateString('en-GB', MONTH_FORMAT);
}

/** Sum of an answers triple `[good, partial, wrong]`. */
export const answerTotal = counts => counts.reduce((sum, count) => sum + count, 0);

/** Share of good answers in whole percent, or null without answers. */
export function goodShare(counts) {
  const total = answerTotal(counts);
  return total > 0 ? Math.round((counts[0] * 100) / total) : null;
}

/** The months of the person without any activity left out at the oldest end, so the table starts at the first month with data. */
export function trimmedMonths(months) {
  const used = months.map(item => item.attempts + item.hidden + item.last_active_exams > 0);
  const oldest = used.lastIndexOf(true);
  return oldest === -1 ? [] : months.slice(0, oldest + 1);
}

/** People sorted by a column; text ascending, numbers descending. */
export function sortPeople(people, key) {
  const value = person => {
    if (key === 'answers') return Object.values(person.answers).reduce((a, b) => a + b, 0);
    return key in person.answers ? person.answers[key] : person[key];
  };
  const sorted = [...people];
  if (key === 'name') return sorted.sort((a, b) => a.name.localeCompare(b.name));
  if (key === 'last_seen_at') return sorted.sort((a, b) => (b.last_seen_at ?? '').localeCompare(a.last_seen_at ?? ''));
  return sorted.sort((a, b) => value(b) - value(a));
}
