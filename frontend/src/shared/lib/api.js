import { isSessionExpired, failureOf, readJson } from './apiErrors.js';
import { queryString } from './query.js';
import { createCache, createPrimed, invalidates, isCacheable } from './requestCache.js';
import { rememberExamCodes } from './examCodes.js';

export const AUTH_EXPIRED_EVENT = 'auth:expired';
const cache = createCache();
const primed = createPrimed();

function csrfToken() {
  return (
    document.cookie
      .split('; ')
      .find(cookie => cookie.startsWith('csrftoken='))
      ?.split('=')[1] ?? ''
  );
}

/** The header that says which version of a question the person saw, so a save of a newer one is refused. */
const seen = version => (version ? { 'If-Match': version } : {});

async function send(path, { method = 'GET', body, headers: extraHeaders = {} } = {}) {
  if (method !== 'GET') primed.clear();
  const arriving = method === 'GET' ? primed.take(path) : undefined;
  if (arriving) {
    const data = await arriving.catch(() => undefined);
    if (data !== undefined) return structuredClone(data);
  }
  const isCached = method === 'GET' && isCacheable(path);
  const cached = isCached ? cache.get(path) : undefined;
  if (cached !== undefined) return cached;
  const generation = cache.generation();
  const isForm = body instanceof FormData;
  const isBinary = body instanceof Blob;
  const contentType = isForm ? {} : { 'Content-Type': isBinary ? 'application/octet-stream' : 'application/json' };
  const headers =
    method === 'GET'
      ? {}
      : { 'X-CSRFToken': csrfToken(), 'X-Requested-With': 'CertPrepper', ...contentType, ...extraHeaders };
  const isWrite = invalidates(path, method);
  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined || isForm || isBinary ? body : JSON.stringify(body),
    });
  } catch (networkError) {
    if (isWrite) cache.clear();
    throw new Error('The server could not be reached. Check your connection and try again.', { cause: networkError });
  }
  const data = response.status === 204 ? null : await readJson(response);
  if (isWrite) cache.clear();
  if (!response.ok) {
    if (!path.startsWith('/api/auth/') && isSessionExpired(response.status, data?.detail))
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    throw failureOf(response, data, path);
  }
  if (data === null && response.status !== 204) throw new Error(`The server sent an unreadable answer: ${path}`);
  if (isCached) cache.set(path, data, generation);
  return data;
}

const readsInFlight = new Map();

/** `send`, except that the same cacheable read asked while it is still on its way shares that one request. */
function request(path, options) {
  if ((options?.method ?? 'GET') !== 'GET' || !isCacheable(path)) return send(path, options);
  if (!readsInFlight.has(path))
    readsInFlight.set(
      path,
      send(path, options).finally(() => readsInFlight.delete(path)),
    );
  return readsInFlight.get(path).then(data => structuredClone(data));
}

/** `verifiedOnly` is false (every question), true (verified ones) or 'own' (verified ones plus the unverified ones the person created). */
const scopeOf = (verifiedOnly, prefix = '') => ({
  [`${prefix}verified_only`]: verifiedOnly && 1,
  [`${prefix}own_unverified`]: verifiedOnly === 'own' && 1,
});
const examPath = (examSlug, { verifiedOnly = false } = {}) =>
  `/api/exams/${examSlug}/${queryString(scopeOf(verifiedOnly))}`;
const progressPath = (examSlug, { size, verifiedOnly, seed }) =>
  `/api/exams/${examSlug}/progress/${queryString({ size, ...scopeOf(verifiedOnly), seed })}`;

const overviewsInFlight = new Map();
const OVERVIEW_PARTS = ['exam', 'progress', 'study', 'attempts'];

/** One request for what a page about an exam reads (exam, progress, study, attempts); the single reads that follow take their answer from it. */
function examOverview(examSlug, { size, verifiedOnly, seed, examVerifiedOnly = false, parts = OVERVIEW_PARTS } = {}) {
  const path = `/api/exams/${examSlug}/overview/${queryString({
    size,
    ...scopeOf(verifiedOnly),
    seed,
    ...scopeOf(examVerifiedOnly, 'exam_'),
    parts: parts.length < OVERVIEW_PARTS.length && parts.join(','),
  })}`;
  if (!overviewsInFlight.has(path)) {
    const sending = send(path).finally(() => overviewsInFlight.delete(path));
    overviewsInFlight.set(path, sending);
  }
  const loading = overviewsInFlight.get(path);
  const part = name => loading.then(data => data[name]);
  const paths = {
    exam: examPath(examSlug, { verifiedOnly: examVerifiedOnly }),
    progress: progressPath(examSlug, { size, verifiedOnly, seed }),
    study: `/api/exams/${examSlug}/study/`,
    attempts: `/api/exams/${examSlug}/attempts/`,
  };
  parts.forEach(name => primed.set(paths[name], part(name)));
  return loading;
}

export const api = {
  examOverview,
  /** Drops cached reads; a check that finished may have changed questions on its own. */
  forgetReads: () => cache.clear(),
  authConfig: () => request('/api/auth/config/'),
  csrf: () => request('/api/auth/csrf/'),
  me: () => request('/api/auth/me/'),
  badges: () => request('/api/auth/badges/'),
  login: (username, password) => request('/api/auth/login/', { method: 'POST', body: { username, password } }),
  logout: () => request('/api/auth/logout/', { method: 'POST' }),
  updateProfile: displayName => request('/api/auth/profile/', { method: 'PATCH', body: { display_name: displayName } }),
  updatePreferences: changes => request('/api/auth/preferences/', { method: 'PATCH', body: changes }),
  providers: () => request('/api/providers/'),
  createProvider: form => request('/api/providers/', { method: 'POST', body: form }),
  updateProviderLevels: (slug, levels) => request(`/api/providers/${slug}/`, { method: 'PATCH', body: { levels } }),
  deleteProvider: slug => request(`/api/providers/${slug}/`, { method: 'DELETE' }),
  createExam: body => request('/api/exams/', { method: 'POST', body }),
  users: () => request('/api/users/'),
  stats: () => request('/api/admin/stats/'),
  deleteUser: id => request(`/api/users/${id}/`, { method: 'DELETE' }),
  updateUser: (id, body) => request(`/api/users/${id}/`, { method: 'PATCH', body }),
  allExams: () => request('/api/exams/').then(rememberExamCodes),
  exams: providerSlug => request(`/api/providers/${providerSlug}/exams/`).then(rememberExamCodes),
  question: id => request(`/api/questions/${id}/`),
  updateQuestion: (id, body, version) =>
    request(`/api/questions/${id}/`, { method: 'PATCH', body, headers: seen(version) }),
  deleteQuestion: (id, version) => request(`/api/questions/${id}/`, { method: 'DELETE', headers: seen(version) }),
  acceptProblem: (questionId, problem, accepted, version) =>
    request(`/api/questions/${questionId}/accept/`, {
      method: 'POST',
      body: { problem, accepted },
      headers: seen(version),
    }),
  verifyQuestion: (id, version) => request(`/api/questions/${id}/verify/`, { method: 'POST', headers: seen(version) }),
  unverifyQuestion: (id, version) =>
    request(`/api/questions/${id}/unverify/`, { method: 'POST', headers: seen(version) }),
  restoreQuestion: (id, version) =>
    request(`/api/questions/${id}/restore/`, { method: 'POST', headers: seen(version) }),
  questionCheck: id => request(`/api/questions/${id}/check/`),
  checkQuestion: id => request(`/api/questions/${id}/check/`, { method: 'POST' }),
  examChecks: examSlug => request(`/api/exams/${examSlug}/checks/`),
  reviewOverview: filters => request(`/api/review/overview/${queryString(filters)}`),
  browseQuestions: ({ page, pageSize, ...filters }) =>
    request(`/api/questions/browse/${queryString({ page, page_size: pageSize, ...filters })}`),
  checkSelected: ids => request('/api/checks/selected/', { method: 'POST', body: { questions: ids } }),
  checkProgress: (ids, since) => request(`/api/checks/selected/${queryString({ since, questions: ids.join(',') })}`),
  deleteExam: examSlug => request(`/api/exams/${examSlug}/`, { method: 'DELETE' }),
  updateExam: (examSlug, body) => request(`/api/exams/${examSlug}/`, { method: 'PATCH', body }),
  similarQuestions: (examSlug, body) => request(`/api/exams/${examSlug}/questions/similar/`, { method: 'POST', body }),
  submitQuestion: (examSlug, body) => request(`/api/exams/${examSlug}/questions/`, { method: 'POST', body }),
  helperTurn: (examSlug, body) =>
    request(examSlug ? `/api/exams/${examSlug}/helper/turn/` : '/api/helper/turn/', { method: 'POST', body }),
  uploadImage: (file, cropOf = null) => {
    const form = new FormData();
    form.append('image', file);
    if (cropOf) {
      form.append('original', cropOf.original);
      form.append('box', cropOf.box.map(Math.round).join(','));
    }
    return request('/api/uploads/', { method: 'POST', body: form });
  },
  cropSource: url => request(`/api/crop-source/${queryString({ url })}`),
  deletedItems: () => request('/api/admin/deleted/'),
  deletedQuestion: id => request(`/api/admin/deleted/questions/${id}/`),
  restoreDeleted: (kind, id) => request('/api/admin/deleted/restore/', { method: 'POST', body: { kind, id } }),
  purgeDeleted: (kind, id) => request('/api/admin/deleted/purge/', { method: 'POST', body: { kind, id } }),
  examAreas: examSlug => request(`/api/exams/${examSlug}/areas/`),
  saveAreas: (examSlug, body) => request(`/api/exams/${examSlug}/areas/`, { method: 'PUT', body }),
  setQuestionArea: (examSlug, number, areaId) =>
    request(`/api/exams/${examSlug}/questions/area/`, { method: 'POST', body: { number, area_id: areaId } }),
  progress: (examSlug, options) => request(progressPath(examSlug, options)),
  saveProgress: (examSlug, number, result, response) =>
    request(`/api/exams/${examSlug}/progress/`, {
      method: 'PUT',
      body: { number, correct: result.correct, total: result.total, ...(response === undefined ? {} : { response }) },
    }),
  study: examSlug => request(`/api/exams/${examSlug}/study/`),
  studyResults: (examSlug, mode, results) =>
    request(`/api/exams/${examSlug}/study/results/`, { method: 'POST', body: { mode, results } }),
  setStudyTags: (examSlug, number, tags, marked) =>
    request(`/api/exams/${examSlug}/study/tags/`, {
      method: 'PUT',
      body: { number, tags, ...(marked === undefined ? {} : { marked }) },
    }),
  renameStudyTag: (examSlug, from, to) =>
    request(`/api/exams/${examSlug}/study/tags/rename/`, { method: 'POST', body: { from, to } }),
  deleteStudyTag: (examSlug, name) =>
    request(`/api/exams/${examSlug}/study/tags/${queryString({ name })}`, { method: 'DELETE' }),
  deleteStudyMarks: (examSlug, mode) =>
    request(`/api/exams/${examSlug}/study/marks/${queryString({ mode })}`, { method: 'DELETE' }),
  notes: examSlug => request(`/api/exams/${examSlug}/study/notes/`),
  note: (examSlug, number) => request(`/api/exams/${examSlug}/study/notes/${number}/`),
  saveNote: (examSlug, number, text) =>
    request(`/api/exams/${examSlug}/study/notes/${number}/`, { method: 'PUT', body: { text } }),
  setStudyHidden: (examSlug, number, hidden) =>
    request(`/api/exams/${examSlug}/study/hidden/`, { method: 'PUT', body: { number, hidden } }),
  userAnalysis: () => request('/api/admin/user-analysis/'),
  userAnalysisOf: userId => request(`/api/admin/user-analysis/${encodeURIComponent(userId)}/`),
  hiddenQuestions: ({ exam, limit } = {}) => request(`/api/admin/hidden-questions/${queryString({ exam, limit })}`),
  deleteStudyResults: (examSlug, { number, mode } = {}) =>
    request(`/api/exams/${examSlug}/study/${number ? `${number}/` : ''}${queryString({ mode })}`, {
      method: 'DELETE',
    }),
  progressAnswers: examSlug => request(`/api/exams/${examSlug}/progress/answers/`),
  voiceTurn: body => request('/api/voice/turn/', { method: 'POST', body }),
  assistants: () => request('/api/auth/assistants/'),
  disconnectAssistant: id => request(`/api/auth/assistants/${encodeURIComponent(id)}/`, { method: 'DELETE' }),
  resetProgress: examSlug => request(`/api/exams/${examSlug}/progress/`, { method: 'DELETE' }),
  startExam: (examSlug, body) => request(`/api/exams/${examSlug}/exam/`, { method: 'POST', body }),
  attempts: examSlug => request(`/api/exams/${examSlug}/attempts/`),
  saveAttempt: (examSlug, body) => request(`/api/exams/${examSlug}/attempts/`, { method: 'POST', body }),
  deleteAttempt: (examSlug, attemptId) =>
    request(`/api/exams/${examSlug}/attempts/${attemptId}/`, { method: 'DELETE' }),
  clearAttempts: examSlug => request(`/api/exams/${examSlug}/attempts/`, { method: 'DELETE' }),
  exportList: (examSlug, { unverified } = {}) =>
    request(`/api/exams/${examSlug}/exports/${queryString({ unverified })}`),
  buildExport: (examSlug, key) => request(`/api/exams/${examSlug}/exports/`, { method: 'POST', body: { key } }),
  adminExports: () => request('/api/admin/exports/'),
  adminBackups: () => request('/api/admin/backups/'),
  startBackup: (body = {}) => request('/api/admin/backups/', { method: 'POST', body }),
  deleteBackup: stamp => request(`/api/admin/backups/${encodeURIComponent(stamp)}/`, { method: 'DELETE' }),
  backupDownloadUrl: stamp => `/api/admin/backups/${encodeURIComponent(stamp)}/download/`,
  refreshExports: body => request('/api/admin/exports/refresh/', { method: 'POST', body }),
  exam: (examSlug, options) => request(examPath(examSlug, options)).then(rememberExamCodes),
  questions: (examSlug, page, pageSize, filters, verifiedOnly, retired = 'hide', seed = '', { numbers, only } = {}) =>
    request(
      `/api/exams/${examSlug}/questions/${queryString({
        page,
        page_size: pageSize,
        ...scopeOf(verifiedOnly),
        area: filters.area,
        context: filters.context,
        type: filters.type,
        tag: filters.tag,
        marked: filters.marked,
        memory: filters.memory,
        include_hidden: filters.includeHidden && 1,
        retired: retired !== 'hide' && retired,
        seed,
        numbers: numbers && 1,
        only: only?.join(','),
      })}`,
    ),
  flagQuestion: (id, body) => request(`/api/questions/${id}/flags/`, { method: 'POST', body }),
  myFlags: ({ exam } = {}) => request(`/api/flags/mine/${queryString({ exam })}`),
  flagsSeen: () => request('/api/flags/seen/', { method: 'POST' }),
  flag: (examSlug, flagId) => request(`/api/flags/${examSlug}/${flagId}/`),
  editFlag: (examSlug, flagId, body) => request(`/api/flags/${examSlug}/${flagId}/`, { method: 'PATCH', body }),
  flagMessage: (examSlug, flagId, text) =>
    request(`/api/flags/${examSlug}/${flagId}/messages/`, { method: 'POST', body: { text } }),
  withdrawFlag: (exam, id) => request(`/api/flags/${exam}/${id}/`, { method: 'DELETE' }),
  resolveFlag: (exam, id, body) => request(`/api/flags/${exam}/${id}/resolve/`, { method: 'POST', body }),
  reviewFlags: ({ exam } = {}) => request(`/api/review/flags/${queryString({ exam })}`),
  retireQuestion: (id, retired, reason = '', version) =>
    request(`/api/questions/${id}/retire/`, { method: 'POST', body: { retired, reason }, headers: seen(version) }),
  imports: () => request('/api/imports/'),
  importJob: id => request(`/api/imports/${id}/`),
  createImport: (filename, size) => request('/api/imports/', { method: 'POST', body: { filename, size } }),
  sendImportPiece: (id, index, piece) => request(`/api/imports/${id}/pieces/${index}/`, { method: 'PUT', body: piece }),
  completeImport: (id, pieces) => request(`/api/imports/${id}/complete/`, { method: 'POST', body: { pieces } }),
  startImport: (id, body) => request(`/api/imports/${id}/start/`, { method: 'POST', body }),
  importItems: (id, { filter, page, pageSize = 10, type = '', q = '' }) =>
    request(`/api/imports/${id}/items/${queryString({ filter, page, page_size: pageSize, type, q })}`),
  editImportItem: (id, index, body) => request(`/api/imports/${id}/items/${index}/`, { method: 'PATCH', body }),
  decideImportItem: (id, index, decision) =>
    request(`/api/imports/${id}/items/${index}/decision/`, { method: 'POST', body: { decision } }),
  bulkImport: (id, action) => request(`/api/imports/${id}/bulk/`, { method: 'POST', body: { action } }),
  updateImportExam: (id, body) => request(`/api/imports/${id}/exam/`, { method: 'PATCH', body }),
  activity: ({ kinds, limit }) => request(`/api/admin/activity/${queryString({ kind: kinds.join(','), limit })}`),
  examPanels: slug => request(`/api/exams/${slug}/panels/`),
  updatePanel: (slug, id, body) => request(`/api/exams/${slug}/panels/${id}/`, { method: 'PATCH', body }),
  retryImport: id => request(`/api/imports/${id}/retry/`, { method: 'POST' }),
  commitImport: id => request(`/api/imports/${id}/commit/`, { method: 'POST' }),
  deleteImport: id => request(`/api/imports/${id}/`, { method: 'DELETE' }),
};
