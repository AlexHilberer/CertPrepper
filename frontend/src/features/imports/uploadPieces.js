import { pause } from '../../shared/lib/polling.js';
const ATTEMPTS = 6;
const MAX_DELAY_MS = 16000;

/** Seconds of waiting before the next try: 1, 2, 4, 8, 16, then 16. */
export const retryDelay = attempt => Math.min(1000 * 2 ** (attempt - 1), MAX_DELAY_MS);

/** A refusal (400, 404, sign-in) will not change by waiting; a network error, 429 or a server error might. */
export const isRetryable = error => error.status === undefined || error.status === 429 || error.status >= 500;

/**
 * Sends `file` piece by piece through `send(index, blob)`, retrying a piece with growing pauses (a
 * piece is safe to send twice); reports `{sent, total}` in bytes; returns the piece count.
 */
export async function uploadPieces(
  file,
  { pieceSize, send, onProgress = () => {}, isCancelled = () => false, sleep = pause },
) {
  const count = Math.max(1, Math.ceil(file.size / pieceSize));
  for (let index = 0; index < count; index += 1) {
    if (isCancelled()) throw new Error('The upload was cancelled.');
    const piece = file.slice(index * pieceSize, (index + 1) * pieceSize);
    for (let attempt = 1; ; attempt += 1) {
      try {
        await send(index, piece);
        break;
      } catch (error) {
        if (attempt === ATTEMPTS || !isRetryable(error)) throw error;
        await sleep(retryDelay(attempt));
        if (isCancelled()) throw new Error('The upload was cancelled.');
      }
    }
    onProgress({ sent: Math.min((index + 1) * pieceSize, file.size), total: file.size });
  }
  return count;
}
