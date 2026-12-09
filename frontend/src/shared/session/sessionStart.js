import { currentUserOrNull } from '../lib/authStart.js';

const NO_ANSWER = 'The server did not answer.';

/**
 * The first calls of a visit, all at once: the sign-in method (not waited for when the browser
 * `remembered` it; `onMode` hears the confirmed one; an `isExternal` mode needs no CSRF cookie), who is signed in and the account counts. A sleeping
 * server is asked again by `poll` for both the method and the person. Resolves with `{ user, badges }`
 * (`user` is null when nobody is signed in).
 */
export async function startSession({ api, poll, remembered, onMode, isExternal = () => false }) {
  const asking = poll(() => api.authConfig()).then(config => {
    if (config) onMode(config.auth_mode);
    return config;
  });
  const signedIn = poll(async () => ({ user: await api.me().catch(currentUserOrNull) }));
  const counts = api.badges().catch(() => null);
  if (remembered) onMode(remembered);
  const config = remembered ? null : await asking;
  if (!remembered && !config) throw new Error(NO_ANSWER);
  if (!isExternal(remembered ?? config.auth_mode)) await api.csrf();
  const answer = await signedIn;
  if (!answer) throw new Error(NO_ANSWER);
  const badges = answer.user ? await counts : null;
  if (answer.user && !badges) console.warn('The counts could not be loaded');
  return { user: answer.user, badges };
}
