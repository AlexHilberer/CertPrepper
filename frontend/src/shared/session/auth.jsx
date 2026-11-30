import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { api, AUTH_EXPIRED_EVENT } from '../lib/api.js';
import { pause, pollUntil, WAKE_RETRY_MS, WAKE_TIMEOUT_MS } from '../lib/polling.js';
import { loginUrlBack, mayRelogin, readEdgeSignIn, SWA_LOGOUT_URL } from '../lib/swaAuth.js';
import { rememberedMode } from './rememberedMode.js';
import { startSession } from './sessionStart.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined);
  const [badges, setBadges] = useState(null);
  const [authMode, setAuthMode] = useState(undefined);
  const [attempt, setAttempt] = useState(0);
  const [edge, setEdge] = useState('checking');
  const userId = user?.id;
  const preloadedFor = useRef(undefined);
  const mode = useRef(undefined);
  mode.current = authMode;

  // Static Web Apps' sign-in lapses after some hours; going through it again returns here without a prompt while Entra's session lives.
  function signInAgain() {
    if (mode.current !== 'azure' || !mayRelogin(globalThis.sessionStorage)) return false;
    window.location.assign(loginUrlBack(window.location.pathname + window.location.search));
    return true;
  }

  useEffect(() => {
    let isCancelled = false;

    async function start() {
      setUser(undefined);
      // Only the first start of the page shows the loading screen; a later retry shows the spinner.
      if (attempt === 0) setEdge('checking');
      // Static Web Apps knows at once, without waking the API, whether anybody is signed in: nobody means the sign-in
      // comes first, with no loading screen and no calls to the API.
      const signIn = await readEdgeSignIn();
      if (isCancelled) return;
      if (signIn.state === 'signed-out') {
        setAuthMode('azure');
        rememberedMode.write('azure');
        setEdge('signed-out');
        setUser(null);
        return;
      }
      setEdge('continue');
      const { user: current, badges: first } = await startSession({
        api,
        // A server that was asleep needs a moment: keep asking, and never guess the sign-in method.
        poll: check =>
          pollUntil(check, {
            sleep: pause,
            isCancelled: () => isCancelled,
            timeoutMs: WAKE_TIMEOUT_MS,
            retryMs: WAKE_RETRY_MS,
          }),
        remembered: rememberedMode.read(),
        onMode: mode => {
          if (isCancelled) return;
          setAuthMode(mode);
          rememberedMode.write(mode);
        },
      });
      if (isCancelled) return;
      preloadedFor.current = current?.id;
      setBadges(first);
      setUser(current);
      if (current && signIn.state === 'signed-in' && signIn.name && signIn.name !== current.display_name)
        setUser(await api.updateProfile(signIn.name).catch(() => current));
    }

    start().catch(() => {
      if (isCancelled) return;
      setAuthMode(null);
      setUser(null);
    });
    const expire = () => signInAgain() || setUser(null);
    window.addEventListener(AUTH_EXPIRED_EVENT, expire);
    return () => {
      isCancelled = true;
      window.removeEventListener(AUTH_EXPIRED_EVENT, expire);
    };
  }, [attempt]);

  // Coming back to the tab after a long break: if the platform no longer knows the person, sign in before they act.
  useEffect(() => {
    if (userId === undefined) return undefined;
    async function check() {
      if (document.visibilityState !== 'visible') return;
      if (mode.current === 'azure' && (await readEdgeSignIn()).state === 'signed-out') signInAgain() || setUser(null);
    }
    document.addEventListener('visibilitychange', check);
    return () => document.removeEventListener('visibilitychange', check);
  }, [userId]);

  useEffect(() => {
    if (userId !== undefined && preloadedFor.current === userId) {
      preloadedFor.current = undefined;
      return undefined;
    }
    setBadges(null);
    if (userId === undefined) return undefined;
    let isCurrent = true;
    api
      .badges()
      .then(next => isCurrent && setBadges(next))
      .catch(failure => console.warn('The counts could not be loaded', failure));
    return () => {
      isCurrent = false;
    };
  }, [userId]);

  const value = {
    user,
    isSettled: user !== undefined,
    showsLoader: edge === 'continue',
    badges,
    authMode,
    retry: () => setAttempt(current => current + 1),
    login: async (username, password) => setUser(await api.login(username, password)),
    logout: async () => {
      if (authMode === 'azure') {
        window.location.assign(SWA_LOGOUT_URL);
        return;
      }
      await api.logout();
      setUser(null);
    },
    savePreferences: async changes => {
      const preferences = await api.updatePreferences(changes);
      setUser(current => ({ ...current, preferences }));
    },
    refreshUser: async () => {
      try {
        const [nextUser, nextBadges] = await Promise.all([api.me(), api.badges().catch(() => null)]);
        setUser(nextUser);
        if (nextBadges) setBadges(nextBadges);
      } catch (failure) {
        console.warn('The account counts could not be refreshed', failure);
      }
    },
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
