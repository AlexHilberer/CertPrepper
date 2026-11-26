import { useEffect, useId, useLayoutEffect, useState, useSyncExternalStore } from 'react';
import { spinners } from '../hooks/loadingLeader.js';

const SLOW_START_MS = 15000;

/** Spinner and error line for a request (of several on one page only the first spinner shows): pass `fetch` (a useFetch result) or `isLoading` and `error`. */
export default function Status({
  fetch,
  isLoading = fetch ? fetch.isLoading && !fetch.data : false,
  error = fetch?.error,
}) {
  const [isSlow, setIsSlow] = useState(false);
  const id = useId();
  const leader = useSyncExternalStore(spinners.subscribe, spinners.leader, spinners.leader);
  const isShown = isLoading && !error;

  useLayoutEffect(() => {
    if (!isShown) return;
    spinners.join(id);
    return () => spinners.leave(id);
  }, [isShown, id]);

  useEffect(() => {
    if (!isLoading) return setIsSlow(false);
    const timer = setTimeout(() => setIsSlow(true), SLOW_START_MS);
    return () => clearTimeout(timer);
  }, [isLoading]);

  if (error)
    return (
      <p className="message message-error" role="alert">
        {error.message}
      </p>
    );
  if (!isLoading || (leader !== undefined && leader !== id)) return null;
  return (
    <>
      <div className="spinner" role="status" aria-label="Loading" />
      {isSlow && <p className="message">Waking up the server after a quiet spell. This takes a few seconds.</p>}
    </>
  );
}
