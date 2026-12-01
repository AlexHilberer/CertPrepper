import { useEffect, useState } from 'react';
import { withId, withoutId } from '../lib/optimistic.js';
import { pageCountOf, parsePage } from '../lib/pagination.js';
import useClampedPage from './useClampedPage.js';
import useFetch from './useFetch.js';
import useIsStale from './useIsStale.js';
import useUrlParams from './useUrlParams.js';

/**
 * A server-paged list whose state lives in the query string. `load({ get, getAll, page })` reads the
 * page; `update(changes)` sets params (arrays repeat a key, empty values drop it) and returns to page 1
 * unless `page` is given. `hide(id)` takes an item off the list at once and `restore(id)` brings it back;
 * the page is read again when every item on it was hidden. `search` is the text box for the `q` param:
 * it applies on `submit`, or after `searchDelay` ms without typing. `isSwitching` is true while the old
 * rows answer another filter, search or page (`items` is empty then); `reload` keeps them in place.
 */
export default function usePagedList({ load, pageSize = 10, searchKey = 'q', searchDelay = null }) {
  const { searchParams, get, getAll, update, search } = useUrlParams({ searchKey, searchDelay });
  const page = parsePage(searchParams.get('page'));
  const found = useFetch(() => load({ get, getAll, page }), [searchParams.toString()]);
  const isSwitching = useIsStale(found.data, searchParams.toString());

  const [hidden, setHidden] = useState(() => new Set());
  const results = found.data?.results ?? [];
  useEffect(() => setHidden(new Set()), [found.data]);
  useEffect(() => {
    if (results.length > 0 && hidden.size >= results.length) found.reload();
  }, [hidden]); // eslint-disable-line react-hooks/exhaustive-deps
  const hide = id => setHidden(previous => withId(previous, id));
  const restore = id => {
    setHidden(previous => withoutId(previous, id));
    found.reload();
  };

  const pageCount = pageCountOf(found.data?.count, pageSize);
  useClampedPage({
    page,
    pageCount,
    isLoaded: Boolean(found.data) && !isSwitching,
    goTo: next => update({ page: next }, { replace: true }),
  });

  return {
    ...found,
    get,
    getAll,
    update,
    page,
    pageCount,
    isSwitching,
    items: isSwitching ? [] : results.filter(item => !hidden.has(item.id)),
    remaining: found.data ? found.data.count - hidden.size : 0,
    hiddenCount: hidden.size,
    hide,
    restore,
    search,
  };
}
