import { PANEL_KIND_LABELS } from '../question/questionTypes.js';
import { emptyResponse, expectedAnswers, gradeQuestion, isAnswered } from '../question/grading.js';

export const DEFAULT_QUESTIONS = 60;
const MINUTES_PER_QUESTION = 1.5;
const SCOPE_LABELS = PANEL_KIND_LABELS;

export const defaultMinutes = count => Math.max(1, Math.round(count * MINUTES_PER_QUESTION));

/**
 * Every solution is one point: a blank, a drop target, a statement, a correct choice, or a
 * self-graded reveal question.
 */
export function maxPoints(question) {
  if (question.type === 'answer_reveal') return 1;
  if (question.type === 'multiple_choice') return question.payload.answers.length;
  return expectedAnswers(question).length;
}

/** Choices earn a point per correct tick and lose one per wrong tick, never below zero. */
export function scoreQuestion(question, response, isSelfGradedCorrect = false) {
  const max = maxPoints(question);
  if (question.type === 'answer_reveal') return { points: isSelfGradedCorrect ? 1 : 0, max };
  if (question.type === 'multiple_choice') {
    const right = response.filter(label => question.payload.answers.includes(label)).length;
    return { points: Math.max(0, right - (response.length - right)), max };
  }
  return { points: gradeQuestion(question, response).correct, max };
}

// Rounded down so a shown 70 % never fails the pass mark.
export const scorePercent = (points, max) => (max ? Math.floor((points * 100) / max) : 0);

export const isPassed = (points, max, passPercent) => max > 0 && points * 100 >= passPercent * max;

/** Case study and scenario questions are scored as groups of their own, next to the exam's areas. */
export function groupLabel(question) {
  return SCOPE_LABELS[question.panel?.kind] ?? question.area ?? 'No area';
}

/** One `{ number, correct, total }` per question for the study record: the points earned out of the points possible. */
export function questionResults(questions, responses, selfGrades) {
  return questions.map(question => {
    const score = scoreQuestion(
      question,
      responses[question.number] ?? emptyResponse(question),
      selfGrades[question.number] === true,
    );
    return { number: question.number, correct: score.points, total: score.max };
  });
}

export function scoreExam(questions, responses, selfGrades) {
  const groups = new Map();
  let points = 0;
  let max = 0;
  for (const question of questions) {
    const score = scoreQuestion(
      question,
      responses[question.number] ?? emptyResponse(question),
      selfGrades[question.number] === true,
    );
    const group = groups.get(groupLabel(question)) ?? { points: 0, max: 0 };
    groups.set(groupLabel(question), { points: group.points + score.points, max: group.max + score.max });
    points += score.points;
    max += score.max;
  }
  const scopeLast = label => Object.values(SCOPE_LABELS).indexOf(label) + 1;
  const rows = [...groups].map(([label, group]) => ({
    label,
    ...group,
    percent: scorePercent(group.points, group.max),
  }));
  rows.sort(
    (first, second) => scopeLast(first.label) - scopeLast(second.label) || first.label.localeCompare(second.label),
  );
  return { points, max, percent: scorePercent(points, max), groups: rows };
}

export const remainingSeconds = (deadline, now = Date.now()) => Math.max(0, Math.ceil((deadline - now) / 1000));

export function formatClock(totalSeconds) {
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad = value => String(value).padStart(2, '0');
  return hours ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
}

/** Weights typed per area (empty = no wish) as the API body, or undefined for an equal spread. */
export function weightsBody(inputs) {
  const entries = Object.entries(inputs).filter(
    ([, text]) => text.trim() !== '' && Number.isFinite(Number(text)) && Number(text) >= 0,
  );
  const weights = Object.fromEntries(entries.map(([area, text]) => [area, Number(text)]));
  return Object.values(weights).some(weight => weight > 0) ? weights : undefined;
}

/** The stored weights of one exam as typed text, only for areas the exam still has. */
export function weightsFromPreference(stored, areas) {
  const known = new Set(areas.map(area => String(area.id)));
  return Object.fromEntries(
    Object.entries(stored ?? {})
      .filter(([area]) => known.has(area))
      .map(([area, weight]) => [area, String(weight)]),
  );
}

/** The preference map with this exam's valid typed weights put in (or removed when none is left). */
export function weightsPreference(map, slug, inputs) {
  const valid = Object.fromEntries(
    Object.entries(inputs)
      .filter(([, text]) => text.trim() !== '' && Number.isFinite(Number(text)) && Number(text) >= 0)
      .map(([area, text]) => [area, Number(text)]),
  );
  const { [slug]: _old, ...others } = map ?? {};
  return Object.keys(valid).length ? { ...others, [slug]: valid } : others;
}

export const needsSelfCheck = questions => questions.some(question => question.type === 'answer_reveal');

export const isScenario = question => question.panel?.kind === 'scenario';

/**
 * Leaving a scenario question locks it for good: the same scenario comes back with another proposed
 * solution, so there is no review.
 */
export function lockAfterLeaving(locked, question, hasSeenIt = true) {
  return hasSeenIt && isScenario(question) && !locked.includes(question.number) ? [...locked, question.number] : locked;
}

/**
 * Indexes the examinee may open: every ordinary question, and of the scenario questions only the
 * next one that is not locked.
 */
export function reachableIndexes(questions, locked, current, hasSeenCurrent = true) {
  const afterLeaving = lockAfterLeaving(locked, questions[current], hasSeenCurrent);
  const next = questions.findIndex(question => isScenario(question) && !afterLeaving.includes(question.number));
  const isOpenNow = index => index === current && !locked.includes(questions[index].number);
  return new Set(
    questions.flatMap((question, index) =>
      !isScenario(question) || index === next || isOpenNow(index) ? [index] : [],
    ),
  );
}

export function answerState(question, response, isLocked) {
  if (isLocked) return 'locked';
  if (question.type === 'answer_reveal') return 'selfcheck';
  return isAnswered(question, response) ? 'answered' : 'open';
}

/** The ordinary question to step back to from the scenario warning, if there is one. */
export function stepBackTarget(questions, current) {
  return questions.findLastIndex((question, index) => index < current && !isScenario(question));
}
