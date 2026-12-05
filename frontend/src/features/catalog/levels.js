const OTHER_GROUP = 'Other';
const RETIRED_GROUP = 'Retired';

/**
 * Groups a provider's exams by level in the provider's order, then Other (no or unknown level),
 * then Retired; empty groups are left out.
 */
export function groupByLevel(exams, levels = []) {
  const active = exams.filter(exam => !exam.is_retired);
  const groups = levels.map(level => ({
    key: `level:${level}`,
    label: level,
    exams: active.filter(exam => exam.level === level),
  }));
  groups.push({ key: 'other', label: OTHER_GROUP, exams: active.filter(exam => !levels.includes(exam.level)) });
  groups.push({ key: 'retired', label: RETIRED_GROUP, exams: exams.filter(exam => exam.is_retired) });
  return groups.filter(group => group.exams.length > 0);
}

/**
 * Every group starts open except Retired; a group the person opened or closed themselves keeps
 * that, and all open while searching.
 */
const isOpenByDefault = key => key !== 'retired';

export function initialOpenKeys(groups, choices, isSearching) {
  return groups.map(group => group.key).filter(key => isSearching || (choices?.[key] ?? isOpenByDefault(key)));
}

/** The remembered choices with one more: the group `key` is open or closed. */
export const withChoice = (choices, key, isOpen) => ({ ...(choices ?? {}), [key]: isOpen });
