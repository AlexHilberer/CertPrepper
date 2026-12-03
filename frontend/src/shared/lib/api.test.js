import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, AUTH_EXPIRED_EVENT } from './api.js';
import { isSessionExpired } from './apiErrors.js';

function reply(status, body, contentType = 'application/json') {
  const text = body === undefined ? '' : typeof body === 'string' ? body : JSON.stringify(body);
  return { ok: status >= 200 && status < 300, status, text: async () => text, headers: { get: () => contentType } };
}

let expired;
beforeEach(() => {
  expired = vi.fn();
  vi.stubGlobal('document', { cookie: 'csrftoken=abc' });
  vi.stubGlobal('window', { dispatchEvent: event => event.type === AUTH_EXPIRED_EVENT && expired() });
});
afterEach(() => vi.unstubAllGlobals());

describe('query builders', () => {
  it('builds the questions query from filters', async () => {
    const fetch = vi.fn(async () => reply(200, { results: [] }));
    vi.stubGlobal('fetch', fetch);
    await api.questions('az-900', 2, 10, { area: ['1', 'none'], context: ['scenario'] }, true, 'only');
    expect(fetch.mock.calls[0][0]).toBe(
      '/api/exams/az-900/questions/?page=2&page_size=10&verified_only=1&area=1&area=none&context=scenario&retired=only',
    );
  });

  it('asks for the verified questions plus the own unverified ones with "own"', async () => {
    const fetch = vi.fn(async () => reply(200, { results: [] }));
    vi.stubGlobal('fetch', fetch);
    await api.questions('az-900', 1, 10, {}, 'own');
    await api.exam('az-900', { verifiedOnly: 'own' });
    expect(fetch.mock.calls[0][0]).toBe(
      '/api/exams/az-900/questions/?page=1&page_size=10&verified_only=1&own_unverified=1',
    );
    expect(fetch.mock.calls[1][0]).toBe('/api/exams/az-900/?verified_only=1&own_unverified=1');
  });

  it('asks for the exports with the own or all unverified questions', async () => {
    const fetch = vi.fn(async () => reply(200, { variants: [] }));
    vi.stubGlobal('fetch', fetch);
    await api.exportList('az-900', { unverified: 'own' });
    await api.exportList('az-900', { unverified: '1' });
    await api.exportList('az-900');
    expect(fetch.mock.calls.map(call => call[0])).toEqual([
      '/api/exams/az-900/exports/?unverified=own',
      '/api/exams/az-900/exports/?unverified=1',
      '/api/exams/az-900/exports/',
    ]);
  });

  it('browses questions with repeated filters and leaves out empty ones', async () => {
    const fetch = vi.fn(async () => reply(200, { results: [] }));
    vi.stubGlobal('fetch', fetch);
    await api.browseQuestions({
      exam: '',
      q: 'sky',
      preset: 'findings',
      area: ['1', '2'],
      verdict: ['outdated'],
      page: 3,
      pageSize: 10,
    });
    expect(fetch.mock.calls[0][0]).toBe(
      '/api/questions/browse/?page=3&page_size=10&q=sky&preset=findings&area=1&area=2&verdict=outdated',
    );
  });

  it('sends assistant messages to the exam, or to the general route while the exam does not exist yet', async () => {
    const fetch = vi.fn(async () => reply(200, {}));
    vi.stubGlobal('fetch', fetch);
    await api.helperTurn('az-900', { message: 'hi' });
    await api.helperTurn('', { message: 'hi', areas: ['Compute'] });
    expect(fetch.mock.calls[0][0]).toBe('/api/exams/az-900/helper/turn/');
    expect(fetch.mock.calls[1][0]).toBe('/api/helper/turn/');
  });

  it('leaves out empty progress options', async () => {
    const fetch = vi.fn(async () => reply(200, {}));
    vi.stubGlobal('fetch', fetch);
    await api.progress('az-900', { size: 5, verifiedOnly: false });
    expect(fetch.mock.calls[0][0]).toBe('/api/exams/az-900/progress/?size=5');
  });
});

describe('reads in flight', () => {
  it('sends one request when the same cacheable read is asked twice at once, and hands each caller its own copy', async () => {
    let finish;
    const fetch = vi.fn(() => new Promise(resolve => (finish = () => resolve(reply(200, { code: 'X' })))));
    vi.stubGlobal('fetch', fetch);
    const both = Promise.all([api.exam('same-read'), api.exam('same-read')]);
    finish();
    const [first, second] = await both;
    expect(fetch).toHaveBeenCalledTimes(1);
    first.code = 'changed';
    expect(second.code).toBe('X');
  });

  it('lets a read that failed be asked again', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(reply(500, { detail: 'down' }))
      .mockResolvedValueOnce(reply(200, { code: 'Y' }));
    vi.stubGlobal('fetch', fetch);
    await expect(api.exam('retry-read')).rejects.toThrow();
    expect((await api.exam('retry-read')).code).toBe('Y');
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it('does not merge writes', async () => {
    const fetch = vi.fn(async () => reply(200, { ok: true }));
    vi.stubGlobal('fetch', fetch);
    await Promise.all([api.updateExam('zz', { title: 'a' }), api.updateExam('zz', { title: 'b' })]);
    expect(fetch).toHaveBeenCalledTimes(2);
  });
});

describe('errors', () => {
  it('sends the guard header on writes only', async () => {
    const fetch = vi.fn(async () => reply(200, {}));
    vi.stubGlobal('fetch', fetch);
    await api.updatePreferences({ page_size: 5 });
    expect(fetch.mock.calls[0][1].headers['X-Requested-With']).toBe('CertPrepper');
    expect(fetch.mock.calls[0][1].headers['X-CSRFToken']).toBe('abc');
  });

  it('treats a permission denial as a normal error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(403, { detail: 'Only admins can delete exams.' })),
    );
    await expect(api.deleteExam('az-900')).rejects.toThrow('Only admins can delete exams.');
    expect(expired).not.toHaveBeenCalled();
  });

  it('signals an expired session on 401 and on a not-signed-in 403', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(401, { detail: 'Nope' })),
    );
    await expect(api.users()).rejects.toThrow('Nope');
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(403, { detail: 'Authentication credentials were not provided.' })),
    );
    await expect(api.users()).rejects.toThrow();
    expect(expired).toHaveBeenCalledTimes(2);
  });

  it('does not signal expiry for auth endpoints', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(401, { detail: 'Bad credentials.' })),
    );
    await expect(api.login('a', 'b')).rejects.toThrow('Bad credentials.');
    expect(expired).not.toHaveBeenCalled();
  });

  it('reads field errors and keeps the status', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(400, { stem: ['Required.'] })),
    );
    const error = await api.submitQuestion('az-900', {}).catch(failure => failure);
    expect(error.fields).toEqual({ stem: 'Required.' });
    expect(error.status).toBe(400);
  });

  it('gives a readable error for a body that is not JSON', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(502, '<html>Bad gateway</html>', 'text/html')),
    );
    await expect(api.users()).rejects.toThrow('Request failed (502): /api/users/');
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(200, '<html>oops</html>', 'text/html')),
    );
    await expect(api.users()).rejects.toThrow('unreadable answer');
  });

  it('turns a network failure into a readable error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch');
      }),
    );
    await expect(api.users()).rejects.toThrow('could not be reached');
  });

  it('accepts an empty 204 answer', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(204)),
    );
    expect(await api.deleteQuestion('az-900.1')).toBeNull();
  });
});

describe('cache', () => {
  it('does not store a read that was in flight when a write cleared the cache', async () => {
    let finishRead;
    const fetch = vi.fn(path =>
      path === '/api/providers/'
        ? new Promise(resolve => {
            finishRead = () => resolve(reply(200, [{ slug: 'old' }]));
          })
        : Promise.resolve(reply(200, {})),
    );
    vi.stubGlobal('fetch', fetch);
    const read = api.providers();
    await api.updateExam('az-900', { is_retired: true });
    finishRead();
    await read;
    fetch.mockImplementation(async () => reply(200, [{ slug: 'new' }]));
    expect(await api.providers()).toEqual([{ slug: 'new' }]);
  });

  it('clears the cache after a failed write too', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(200, [{ slug: 'cached' }])),
    );
    await api.allExams();
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(500, { detail: 'Boom' })),
    );
    await expect(api.updateExam('az-900', {})).rejects.toThrow('Boom');
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(200, [{ slug: 'fresh' }])),
    );
    expect(await api.allExams()).toEqual([{ slug: 'fresh' }]);
  });
});

describe('forgetReads', () => {
  it('makes the next cached read go to the server', async () => {
    api.forgetReads();
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(200, [{ slug: 'old' }])),
    );
    await api.allExams();
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(200, [{ slug: 'new' }])),
    );
    expect(await api.allExams()).toEqual([{ slug: 'old' }]);
    api.forgetReads();
    expect(await api.allExams()).toEqual([{ slug: 'new' }]);
  });
});

describe('isSessionExpired', () => {
  it('only counts 401 and not-signed-in 403', () => {
    expect(isSessionExpired(401)).toBe(true);
    expect(isSessionExpired(403, 'CSRF Failed: token missing')).toBe(true);
    expect(isSessionExpired(403, 'Only admins can do this.')).toBe(false);
    expect(isSessionExpired(500, 'Authentication credentials were not provided.')).toBe(false);
  });
});

describe('question checks', () => {
  it('reads and queues checks of a question and an exam', async () => {
    const fetch = vi.fn(async () => reply(202, { queued: 1 }));
    vi.stubGlobal('fetch', fetch);
    await api.checkQuestion('az-900.7');
    await api.checkSelected(['az-900.5', 'az-900.6']);
    const [question, exam] = fetch.mock.calls;
    expect(question[0]).toBe('/api/questions/az-900.7/check/');
    expect(question[1].method).toBe('POST');
    expect(exam[0]).toBe('/api/checks/selected/');
    expect(JSON.parse(exam[1].body)).toEqual({ questions: ['az-900.5', 'az-900.6'] });
  });

  it('reads the check of a question and the checks of an exam with GET', async () => {
    const fetch = vi.fn(async () => reply(200, { checkable: false }));
    vi.stubGlobal('fetch', fetch);
    await api.questionCheck('az-900.7');
    await api.examChecks('az-900');
    expect(fetch.mock.calls.map(call => call[0])).toEqual([
      '/api/questions/az-900.7/check/',
      '/api/exams/az-900/checks/',
    ]);
  });
});

describe('backups', () => {
  it('lists, starts and deletes backups and builds the download link', async () => {
    const fetch = vi.fn(async () => reply(200, { backups: [] }));
    vi.stubGlobal('fetch', fetch);
    await api.adminBackups();
    await api.startBackup();
    await api.startBackup({ include_exports: false });
    fetch.mockResolvedValueOnce(reply(204));
    await api.deleteBackup('20261117T131800Z');
    const [list, start, startWithout, remove] = fetch.mock.calls;
    expect(list[0]).toBe('/api/admin/backups/');
    expect(list[1].method).toBe('GET');
    expect(start[1].method).toBe('POST');
    expect(JSON.parse(start[1].body)).toEqual({});
    expect(JSON.parse(startWithout[1].body)).toEqual({ include_exports: false });
    expect(start[1].headers['X-Requested-With']).toBe('CertPrepper');
    expect(remove[0]).toBe('/api/admin/backups/20261117T131800Z/');
    expect(remove[1].method).toBe('DELETE');
    expect(api.backupDownloadUrl('20261117T131800Z')).toBe('/api/admin/backups/20261117T131800Z/download/');
  });

  it('reports a backup that is already running with the server text', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply(409, { detail: 'A backup is already running.' })),
    );
    await expect(api.startBackup()).rejects.toThrow('A backup is already running.');
  });
});

describe('exam overview', () => {
  const overview = {
    exam: { slug: 'ov-1' },
    progress: { total: 3 },
    study: { boxes: {} },
    attempts: [],
  };

  it('answers the single reads that follow from one request', async () => {
    const fetch = vi.fn(async () => reply(200, overview));
    vi.stubGlobal('fetch', fetch);
    const loading = api.examOverview('ov-1', { size: 5, verifiedOnly: true });
    const reads = await Promise.all([
      api.exam('ov-1'),
      api.progress('ov-1', { size: 5, verifiedOnly: true }),
      api.study('ov-1'),
      api.attempts('ov-1'),
    ]);
    await loading;
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch.mock.calls[0][0]).toBe('/api/exams/ov-1/overview/?size=5&verified_only=1');
    expect(reads).toEqual([overview.exam, overview.progress, overview.study, overview.attempts]);
  });

  it('reads a second time from the server and falls back when the bundle fails', async () => {
    const fetch = vi.fn(async path => (path.includes('/overview/') ? reply(500, { detail: 'down' }) : reply(200, [])));
    vi.stubGlobal('fetch', fetch);
    const loading = api.examOverview('ov-2', { size: 5 });
    expect(await api.attempts('ov-2')).toEqual([]);
    await loading.catch(() => {});
    expect(await api.attempts('ov-2')).toEqual([]);
    expect(fetch.mock.calls.map(call => call[0])).toEqual([
      '/api/exams/ov-2/overview/?size=5',
      '/api/exams/ov-2/attempts/',
      '/api/exams/ov-2/attempts/',
    ]);
  });
});
