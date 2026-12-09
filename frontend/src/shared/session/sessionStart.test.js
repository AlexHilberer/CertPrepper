import { describe, expect, it } from 'vitest';
import { pollUntil } from '../lib/polling.js';
import { startSession } from './sessionStart.js';

const poll = check => pollUntil(check, { sleep: async () => {}, timeoutMs: 5, retryMs: 0, now: counter() });
const counter = () => {
  let ticks = 0;
  return () => (ticks += 1);
};

const unauthorized = Object.assign(new Error('no'), { status: 401 });

function fakeApi(overrides = {}) {
  const calls = [];
  const api = {
    authConfig: async () => (calls.push('config'), { auth_mode: 'external' }),
    me: async () => (calls.push('me'), { username: 'ada' }),
    badges: async () => (calls.push('badges'), { flag_review_count: 2 }),
    csrf: async () => calls.push('csrf'),
    ...overrides,
  };
  return { api, calls };
}

describe('startSession', () => {
  it('asks for the method, the person and the counts without waiting for each other', async () => {
    const order = [];
    let release;
    const gate = new Promise(resolve => (release = resolve));
    const { api } = fakeApi({
      authConfig: async () => (order.push('config started'), await gate, { auth_mode: 'external' }),
      me: async () => (order.push('me started'), { username: 'ada' }),
      badges: async () => (order.push('badges started'), null),
    });
    const running = startSession({ api, poll, remembered: null, onMode: () => {} });
    await Promise.resolve();
    await Promise.resolve();
    expect(order).toEqual(['config started', 'me started', 'badges started']);
    release();
    expect((await running).user).toEqual({ username: 'ada' });
  });

  it('does not wait for the method when this browser remembers it', async () => {
    const modes = [];
    const { api } = fakeApi({ authConfig: () => new Promise(() => {}) });
    const result = await startSession({ api, poll, remembered: 'external', onMode: mode => modes.push(mode) });
    expect(result.user).toEqual({ username: 'ada' });
    expect(modes).toEqual(['external']);
  });

  it('reports the confirmed method too, so a changed one replaces the remembered one', async () => {
    const modes = [];
    const { api } = fakeApi({ authConfig: async () => ({ auth_mode: 'local' }) });
    await startSession({ api, poll, remembered: 'external', onMode: mode => modes.push(mode) });
    await Promise.resolve();
    expect(modes).toEqual(['external', 'local']);
  });

  it('fetches the CSRF cookie unless the method is an external one', async () => {
    const external = fakeApi();
    await startSession({
      api: external.api,
      poll,
      remembered: null,
      onMode: () => {},
      isExternal: mode => mode === 'external',
    });
    expect(external.calls).not.toContain('csrf');
    const local = fakeApi({ authConfig: async () => ({ auth_mode: 'local' }) });
    await startSession({ api: local.api, poll, remembered: null, onMode: () => {} });
    expect(local.calls).toContain('csrf');
  });

  it('treats a 401 as nobody signed in and skips the counts', async () => {
    const { api } = fakeApi({ me: async () => Promise.reject(unauthorized) });
    expect(await startSession({ api, poll, remembered: null, onMode: () => {} })).toEqual({ user: null, badges: null });
  });

  it('asks the person again while the server wakes up, but not after a 401', async () => {
    let tries = 0;
    const { api } = fakeApi({
      me: async () => {
        tries += 1;
        if (tries < 3) throw Object.assign(new Error('gateway'), { status: 502 });
        return { username: 'ada' };
      },
    });
    expect((await startSession({ api, poll, remembered: null, onMode: () => {} })).user).toEqual({ username: 'ada' });
    expect(tries).toBe(3);
  });

  it('gives up when the server never answers', async () => {
    const { api } = fakeApi({ authConfig: async () => Promise.reject(new Error('down')) });
    await expect(startSession({ api, poll, remembered: null, onMode: () => {} })).rejects.toThrow('did not answer');
  });

  it('keeps going when only the counts fail', async () => {
    const { api } = fakeApi({ badges: async () => Promise.reject(new Error('no counts')) });
    expect(await startSession({ api, poll, remembered: null, onMode: () => {} })).toEqual({
      user: { username: 'ada' },
      badges: null,
    });
  });
});
