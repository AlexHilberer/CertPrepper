import { useSearchParams } from 'react-router-dom';
import { useAuth } from '../../shared/session/auth.jsx';
import { FILTER_KEYS } from '../../domain/study/filterGroups.js';
import { parseFocus, parseRetired, parseSeed, runnerQuery, runnerSettings } from './preferences.js';

/**
 * The runner's page, size, filters, shuffle seeds (`random` orders the questions, `mix` mixes the
 * answer options) and flags, the question to `focus` and the one `question` to show alone, as read from the URL (validated), with `goTo` to change them.
 */
export default function useRunnerParams() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { preferences } = useAuth().user;
  const { page, pageSize, isVerifiedOnly, isOwnUnverified } = runnerSettings(searchParams, preferences);
  const filters = Object.fromEntries(FILTER_KEYS.map(key => [key, searchParams.getAll(key)]));
  const retired = parseRetired(searchParams.get('retired'));
  const random = parseSeed(searchParams.get('random'));
  const mix = parseSeed(searchParams.get('mix'));
  const focus = parseFocus(searchParams.get('focus'));
  const question = parseFocus(searchParams.get('question'));
  const current = {
    page,
    size: pageSize,
    filters,
    verifiedOnly: isVerifiedOnly,
    ownUnverified: isOwnUnverified,
    retired,
    random,
    mix,
    question,
  };

  function goTo(changes, { replace = false, scroll = true } = {}) {
    setSearchParams(runnerQuery({ ...current, ...changes }, preferences), { replace });
    if (scroll) window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  return {
    page,
    pageSize,
    filters,
    isVerifiedOnly,
    isOwnUnverified,
    retired,
    random,
    mix,
    focus,
    question,
    goTo,
    preferences,
  };
}
