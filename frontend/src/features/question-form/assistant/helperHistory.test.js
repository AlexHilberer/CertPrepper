import { describe, expect, it } from 'vitest';
import {
  historyForRequest,
  loadMessages,
  MAX_AGE_MS,
  MAX_SENT_TURNS,
  MAX_SESSIONS,
  MAX_STORED_MESSAGES,
  pruneSessions,
  saveMessages,
  sessionKeyFor,
} from './helperHistory.js';
import { memoryStorage } from '../../../testing/memoryStorage.js';

const message = (role, content, images = []) => ({ id: `${role}-${content}`, role, content, images });

describe('sessionKeyFor', () => {
  it('has one session per existing question, per import candidate and per new question', () => {
    expect(sessionKeyFor({ questionId: 'az-900.5' })).toBe('question:az-900.5');
    expect(sessionKeyFor({ importJobId: 'j1', importIndex: 3 })).toBe('import:j1:3');
    expect(sessionKeyFor({ newId: 'abc' })).toBe('new:abc');
    expect(sessionKeyFor({ newId: 'abc' })).not.toBe(sessionKeyFor({ newId: 'def' }));
  });
});

describe('saving and loading a conversation', () => {
  it('keeps the messages of one session apart from another', () => {
    const storage = memoryStorage();
    saveMessages(storage, 'new:a', [message('user', 'hello')]);
    saveMessages(storage, 'new:b', [message('user', 'other')]);
    expect(loadMessages(storage, 'new:a').map(item => item.content)).toEqual(['hello']);
    expect(loadMessages(storage, 'new:c')).toEqual([]);
  });

  it('keeps only the newest stored messages and forgets an emptied session', () => {
    const storage = memoryStorage();
    const many = Array.from({ length: MAX_STORED_MESSAGES + 5 }, (_, index) => message('user', `m${index}`));
    saveMessages(storage, 'k', many);
    const loaded = loadMessages(storage, 'k');
    expect(loaded).toHaveLength(MAX_STORED_MESSAGES);
    expect(loaded.at(-1).content).toBe(`m${MAX_STORED_MESSAGES + 4}`);
    saveMessages(storage, 'k', []);
    expect(storage.length).toBe(0);
  });

  it('survives broken or missing storage', () => {
    expect(loadMessages(memoryStorage({ 'certprepper.helper.k': '{broken' }), 'k')).toEqual([]);
    const throwing = {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('blocked');
      },
    };
    expect(loadMessages(throwing, 'k')).toEqual([]);
    expect(() => saveMessages(throwing, 'k', [message('user', 'x')])).not.toThrow();
  });
});

describe('pruneSessions', () => {
  it('forgets sessions older than two weeks and leaves other storage alone', () => {
    const now = Date.now();
    const storage = memoryStorage({
      'certprepper.helper.old': JSON.stringify({ touchedAt: now - MAX_AGE_MS - 1000, messages: [] }),
      'certprepper.helper.fresh': JSON.stringify({ touchedAt: now - 1000, messages: [] }),
      'certprepper.theme': 'dark',
    });
    pruneSessions(storage, now);
    expect(storage.getItem('certprepper.helper.old')).toBeNull();
    expect(storage.getItem('certprepper.helper.fresh')).not.toBeNull();
    expect(storage.getItem('certprepper.theme')).toBe('dark');
  });

  it('keeps only the newest sessions', () => {
    const now = Date.now();
    const initial = {};
    for (let index = 0; index < MAX_SESSIONS + 3; index += 1) {
      initial[`certprepper.helper.s${index}`] = JSON.stringify({ touchedAt: now - index * 1000, messages: [] });
    }
    const storage = memoryStorage(initial);
    pruneSessions(storage, now);
    expect(storage.length).toBe(MAX_SESSIONS);
    expect(storage.getItem(`certprepper.helper.s${MAX_SESSIONS + 2}`)).toBeNull();
    expect(storage.getItem('certprepper.helper.s0')).not.toBeNull();
  });
});

describe('historyForRequest', () => {
  it('sends role and text, notes attached pictures, skips empty turns and keeps the last turns', () => {
    const history = historyForRequest([
      message('user', '', ['/api/uploads/a.png']),
      message('assistant', 'Made a question.'),
      message('user', 'the answer is C', ['/api/uploads/b.png', '/api/uploads/c.png']),
      message('assistant', ''),
    ]);
    expect(history).toEqual([
      { role: 'user', content: '[attached 1 picture]' },
      { role: 'assistant', content: 'Made a question.' },
      { role: 'user', content: 'the answer is C [attached 2 pictures]' },
    ]);
    const long = Array.from({ length: MAX_SENT_TURNS + 7 }, (_, index) => message('user', `t${index}`));
    expect(historyForRequest(long)).toHaveLength(MAX_SENT_TURNS);
    expect(historyForRequest(long).at(-1).content).toBe(`t${MAX_SENT_TURNS + 6}`);
  });
});
