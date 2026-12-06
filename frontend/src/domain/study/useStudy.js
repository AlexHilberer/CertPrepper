import { useCallback, useEffect, useState } from 'react';
import { api } from '../../shared/lib/api.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { useNotify } from '../../shared/session/notify.jsx';
import { EMPTY_STUDY, allTags, isMarked, tagsOf, withHidden, withResult, withTags } from './studyRecord.js';

/**
 * The person's study record of one exam (boxes, tags, difficult marks, results per mode) and the actions that
 * change it. `study` is null while it loads; when it cannot be loaded the record is empty, so a screen still works.
 */
export default function useStudy(examSlug) {
  const fetched = useFetch(() => api.study(examSlug), [examSlug]);
  const noteList = useFetch(() => api.notes(examSlug), [examSlug]);
  const [record, setRecord] = useState(null);
  const [noted, setNoted] = useState([]);
  const banners = useNotify();
  useEffect(() => setRecord(fetched.data), [fetched.data]);
  useEffect(() => setNoted(noteList.data?.numbers ?? []), [noteList.data]);
  const study = record ?? (fetched.error ? EMPTY_STUDY : null);

  const fail = useCallback(
    (id, text) => {
      banners.show({ id, tone: 'error', text });
      fetched.reload();
    },
    [banners, fetched.reload],
  );

  const setTags = useCallback(
    async (number, tags, marked) => {
      setRecord(current => (current ? withTags(current, number, tags, marked) : current));
      try {
        const saved = await api.setStudyTags(examSlug, number, tags, marked);
        setRecord(current => ({ ...current, ...saved }));
      } catch (error) {
        fail('study-tags-not-saved', `The tags could not be saved: ${error.message}`);
      }
    },
    [examSlug, fail],
  );

  /** Hides a question for the person only (or brings it back); a failure is thrown after the record is read again. */
  const setHidden = useCallback(
    async (number, hidden) => {
      setRecord(current => (current ? withHidden(current, number, hidden) : current));
      try {
        await api.setStudyHidden(examSlug, number, hidden);
      } catch (error) {
        fetched.reload();
        throw error;
      }
    },
    [examSlug, fetched.reload],
  );

  /** Reports one checked question; `replace` corrects the result just reported (`previousBox` is the box before it). */
  const report = useCallback(
    async (mode, number, result, { replace = false, previousBox } = {}) => {
      setRecord(current =>
        current ? withResult(current, number, result, replace ? previousBox : undefined, mode) : current,
      );
      try {
        await api.studyResults(examSlug, mode, [
          { number, correct: result.correct, total: result.total, ...(replace ? { replace: true } : {}) },
        ]);
      } catch (error) {
        fail('study-result-not-saved', `Your result could not be saved: ${error.message}`);
      }
    },
    [examSlug, fail],
  );

  const renameTag = useCallback(
    async (from, to) => {
      try {
        const saved = await api.renameStudyTag(examSlug, from, to);
        setRecord(current => ({ ...current, ...saved }));
      } catch (error) {
        fail('study-tag-not-renamed', `The tag could not be renamed: ${error.message}`);
      }
    },
    [examSlug, fail],
  );

  const deleteTag = useCallback(
    async name => {
      try {
        await api.deleteStudyTag(examSlug, name);
      } catch (error) {
        banners.show({
          id: 'study-tag-not-deleted',
          tone: 'error',
          text: `The tag could not be deleted: ${error.message}`,
        });
      }
      fetched.reload();
    },
    [examSlug, banners, fetched.reload],
  );

  const markNote = useCallback(
    (number, has) =>
      setNoted(current => (has ? [...new Set([...current, number])] : current.filter(n => n !== number))),
    [],
  );

  /** What a question card needs to show and change its tags and mark, and to open its private note. */
  const forQuestion = useCallback(
    number =>
      study && {
        tags: tagsOf(study, number),
        isMarked: isMarked(study, number),
        allTags: allTags(study),
        onChange: (tags, marked) => setTags(number, tags, marked),
        note: { exam: examSlug, has: noted.includes(number), onSaved: has => markNote(number, has) },
      },
    [study, setTags, noted, markNote, examSlug],
  );

  return {
    study,
    error: fetched.error,
    isLoading: study === null,
    reload: fetched.reload,
    setTags,
    setHidden,
    report,
    renameTag,
    deleteTag,
    forQuestion,
  };
}
