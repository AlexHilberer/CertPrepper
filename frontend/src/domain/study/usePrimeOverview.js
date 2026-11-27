import { useEffect } from 'react';
import { api } from '../../shared/lib/api.js';

/** Asks for the reads of an exam page in one request; call it before the hooks that make the single reads. */
export default function usePrimeOverview(examSlug, options) {
  useEffect(() => {
    api.examOverview(examSlug, options).catch(() => {});
  }, [examSlug, JSON.stringify(options)]); // eslint-disable-line react-hooks/exhaustive-deps
}
