import { emptyDraft } from '../domain/question/draftConvert.js';

export function draft(overrides) {
  return { ...emptyDraft(), areaId: '7', stem: 'What?', ...overrides };
}
