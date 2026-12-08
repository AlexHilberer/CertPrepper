import { CONTEXT_LABELS, TYPE_LABELS } from '../question/questionTypes.js';
import { MEMORY_GROUPS, memoryGroupOf } from './leitner.js';
import { cleanTag } from './studyRecord.js';

/** The URL and API names of every filter group, in the order the menu shows them. */
export const FILTER_KEYS = ['area', 'context', 'type', 'tag', 'marked', 'memory'];

/** The filter selection a link carries in its query string (`?tag=vnet&memory=poor`), for the screens that start from it. */
export function selectionFromParams(params) {
  return Object.fromEntries(
    FILTER_KEYS.map(key => [key, key === 'tag' ? params.getAll(key).map(cleanTag) : params.getAll(key)]),
  );
}

/** The query string of a selection (`tag=vnet`), without the question mark; empty groups are left out. */
export function queryOfSelection(selection) {
  const params = new URLSearchParams();
  for (const key of FILTER_KEYS) for (const value of selection[key] ?? []) params.append(key, value);
  return params.toString();
}

/** The groups that come from what the person did: their tags, the difficult mark and how well they know a question. */
function studyGroups(exam, study) {
  const groups = [];
  const total = exam.areas.reduce((sum, area) => sum + area.count, 0);
  const tags = Object.entries(study.tags ?? {}).sort(([first], [second]) => first.localeCompare(second));
  if (tags.length > 0) {
    groups.push({
      key: 'tag',
      title: 'My tags',
      unit: 'tags',
      options: tags.map(([name, numbers]) => ({ value: name, label: name, count: numbers.length })),
    });
  }
  const marked = (study.marked ?? []).length;
  if (marked > 0) {
    groups.push({
      key: 'marked',
      title: 'Difficult',
      unit: 'marks',
      options: [
        { value: '1', label: 'Marked as difficult', count: marked },
        { value: '0', label: 'Not marked', count: Math.max(0, total - marked) },
      ],
    });
  }
  const boxes = Object.values(study.boxes ?? {});
  if (boxes.some(box => box > 0)) {
    const counts = { new: Math.max(0, total - boxes.filter(box => box > 0).length), poor: 0, medium: 0, good: 0 };
    for (const box of boxes) if (box > 0) counts[memoryGroupOf(box)] += 1;
    groups.push({
      key: 'memory',
      title: 'How well I know it',
      unit: 'levels',
      options: MEMORY_GROUPS.map(group => ({ value: group.value, label: group.label, count: counts[group.value] })),
    });
  }
  return groups;
}

/**
 * The filter groups an exam offers: areas, contexts, question types, and with the person's `study` record their tags,
 * difficult mark and memory; each only when there is something to choose.
 */
export function filterGroups(exam, study = null) {
  const groups = [];
  if (exam.areas.length > 1) {
    groups.push({
      key: 'area',
      title: 'Areas',
      unit: 'areas',
      options: exam.areas.map(area => ({ value: String(area.id), label: area.name || 'No area', count: area.count })),
    });
  }
  const contexts = exam.contexts.filter(context => context.count > 0);
  if (contexts.length > 1) {
    groups.push({
      key: 'context',
      title: 'Context',
      unit: 'contexts',
      options: contexts.map(context => ({
        value: context.kind,
        label: CONTEXT_LABELS[context.kind] ?? context.kind,
        count: context.count,
      })),
    });
  }
  const types = Object.entries(exam.type_counts ?? {}).filter(([type, count]) => count > 0 && TYPE_LABELS[type]);
  if (types.length > 1) {
    groups.push({
      key: 'type',
      title: 'Question type',
      unit: 'types',
      options: Object.keys(TYPE_LABELS)
        .filter(type => types.some(([name]) => name === type))
        .map(type => ({ value: type, label: TYPE_LABELS[type], count: exam.type_counts[type] })),
    });
  }
  return study ? [...groups, ...studyGroups(exam, study)] : groups;
}

/** The selection without values the groups do not offer (a stale or hand-edited URL). */
export function knownSelection(groups, selected) {
  return Object.fromEntries(
    groups.map(group => {
      const offered = group.options.map(option => option.value);
      return [group.key, (selected[group.key] ?? []).filter(value => offered.includes(value))];
    }),
  );
}

export function summarize(groups, selected) {
  const known = knownSelection(groups, selected);
  const parts = groups
    .filter(group => known[group.key].length > 0)
    .map(group => {
      const values = known[group.key];
      return values.length === 1
        ? group.options.find(option => option.value === values[0]).label
        : `${values.length} ${group.unit}`;
    });
  return parts.length ? parts.join(' · ') : 'All questions';
}
