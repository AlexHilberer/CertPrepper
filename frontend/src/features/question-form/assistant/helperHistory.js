import { pluralize } from '../../../shared/lib/format.js';
// The question assistant's conversation lives only in this browser (localStorage), one session per question.
const PREFIX = 'certprepper.helper.';
export const MAX_SESSIONS = 50;
export const MAX_AGE_MS = 14 * 24 * 60 * 60 * 1000;
export const MAX_STORED_MESSAGES = 60;
export const MAX_SENT_TURNS = 20;

const storageName = key => `${PREFIX}${key}`;

function safely(action, fallback) {
  try {
    return action();
  } catch {
    return fallback;
  }
}

export function newId() {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
}

/** The session key of what is being worked on: an existing question, an import candidate, or a new question. */
export function sessionKeyFor({ questionId, importJobId, importIndex, newId: freshId }) {
  if (questionId) return `question:${questionId}`;
  if (importJobId) return `import:${importJobId}:${importIndex}`;
  return `new:${freshId}`;
}

export function loadMessages(storage, key) {
  return safely(() => {
    const stored = JSON.parse(storage.getItem(storageName(key)) ?? 'null');
    return Array.isArray(stored?.messages) ? stored.messages : [];
  }, []);
}

export function saveMessages(storage, key, messages, now = Date.now()) {
  safely(() => {
    if (messages.length === 0) storage.removeItem(storageName(key));
    else
      storage.setItem(
        storageName(key),
        JSON.stringify({ touchedAt: now, messages: messages.slice(-MAX_STORED_MESSAGES) }),
      );
  }, null);
}

/** Forgets sessions older than two weeks and keeps only the newest MAX_SESSIONS. */
export function pruneSessions(storage, now = Date.now()) {
  safely(() => {
    const entries = [];
    for (let position = 0; position < storage.length; position += 1) {
      const name = storage.key(position);
      if (!name?.startsWith(PREFIX)) continue;
      entries.push({ name, touchedAt: safely(() => JSON.parse(storage.getItem(name)).touchedAt, 0) ?? 0 });
    }
    entries.sort((a, b) => b.touchedAt - a.touchedAt);
    entries.forEach((entry, position) => {
      if (position >= MAX_SESSIONS || now - entry.touchedAt > MAX_AGE_MS) storage.removeItem(entry.name);
    });
  }, null);
}

const pictureNote = count => `[attached ${pluralize(count, 'picture')}]`;

/** The earlier messages as the server wants them: role and text, the last MAX_SENT_TURNS. */
export function historyForRequest(messages) {
  return messages
    .filter(message => message.content?.trim() || message.images?.length)
    .slice(-MAX_SENT_TURNS)
    .map(message => ({
      role: message.role,
      content: [message.content?.trim(), message.images?.length ? pictureNote(message.images.length) : '']
        .filter(Boolean)
        .join(' '),
    }));
}
