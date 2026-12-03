import { useEffect, useMemo, useReducer, useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { countStates } from '../../domain/exam/exportOptions.js';
import {
  examsToQueue,
  initialRebuild,
  queuedKeys,
  rebuildProgress,
  rebuildReducer,
  withBuilding,
} from './rebuildProgress.js';
import useFetch from '../../shared/hooks/useFetch.js';
import useBuildPolling from '../../domain/exam/useBuildPolling.js';

const POLL_MS = 8000;

/** The admin PDF list with queueing (one exam per request) and progress, polling while PDFs are building. */
export default function useRebuildQueue() {
  const exams = useFetch(api.adminExports, []);
  const [state, dispatch] = useReducer(rebuildReducer, initialRebuild);
  const [error, setError] = useState(null);
  const [queuedNow, setQueuedNow] = useState(() => new Set());
  const rows = useMemo(() => withBuilding(exams.data ?? [], queuedNow), [exams.data, queuedNow]);
  const variants = rows.flatMap(exam => exam.variants);
  const counts = countStates(variants);

  useEffect(() => {
    if (!exams.data) return;
    setQueuedNow(new Set());
    dispatch({ type: 'refetched', building: counts.building, failed: counts.failed });
  }, [exams.data]);
  // A slow list must not be asked for again before it has answered.
  useBuildPolling(variants, () => (exams.isLoading ? undefined : exams.reload()), POLL_MS);

  const markBuilding = keys => setQueuedNow(current => new Set([...current, ...keys]));

  async function rebuild(mode, onlySlug = null) {
    const targets = examsToQueue(rows, mode, onlySlug);
    if (targets.length === 0) return;
    setError(null);
    dispatch({ type: 'queue-started', total: targets.length });
    let queued = 0;
    try {
      for (const [index, slug] of targets.entries()) {
        const result = await api.refreshExports({ mode, exam: slug });
        queued += result.queued;
        markBuilding(
          queuedKeys(
            rows.find(exam => exam.slug === slug),
            mode,
          ),
        );
        dispatch({ type: 'queue-step', done: index + 1, queued: result.queued });
      }
    } catch (queueError) {
      setError(`Queuing stopped after ${queued} PDFs: ${queueError.message}`);
    }
    dispatch({ type: 'queue-ended' });
    exams.reload();
  }

  async function buildOne(slug, key) {
    setError(null);
    try {
      await api.buildExport(slug, key);
      markBuilding([key]);
      dispatch({ type: 'one-queued' });
    } catch (buildError) {
      setError(buildError.message);
    }
    exams.reload();
  }

  return {
    exams,
    rows,
    counts,
    queue: state.queue,
    finished: state.finished,
    progress: rebuildProgress(state.queued, counts.building),
    error,
    rebuild,
    buildOne,
  };
}
