import { useEffect, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import Breadcrumbs from '../../shared/ui/Breadcrumbs.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import Status from '../../shared/ui/Status.jsx';
import useFocusZone from '../../shared/hooks/useFocusZone.js';
import useFetch from '../../shared/hooks/useFetch.js';
import { loadNumbers } from '../../domain/study/questionPool.js';
import usePrimeOverview from '../../domain/study/usePrimeOverview.js';
import useStudy from '../../domain/study/useStudy.js';
import { useAuth } from '../../shared/session/auth.jsx';
import { cardsStore } from './cardsStore.js';
import { EMPTY_COUNTS } from './session.js';
import { selectionFromParams } from '../../domain/study/filterGroups.js';
import CardSession from './CardSession.jsx';
import CardSetup from './CardSetup.jsx';
import Summary from './Summary.jsx';

function CardsPage({ providerSlug, examSlug }) {
  const { user } = useAuth();
  const includeOwn = user.preferences.own_unverified_cards;
  const scope = includeOwn ? 'own' : true;
  usePrimeOverview(examSlug, { parts: ['exam', 'study'], examVerifiedOnly: scope });
  const exam = useFetch(() => api.exam(examSlug, { verifiedOnly: scope }), [examSlug, scope]);
  const studied = useStudy(examSlug);
  const [searchParams, setSearchParams] = useSearchParams();
  const [saved] = useState(() => (searchParams.get('resume') ? cardsStore.load(user.id, examSlug) : null));
  const [selected, setSelected] = useState(() => saved?.selected ?? selectionFromParams(searchParams));
  const [phase, setPhase] = useState(saved ? 'loading' : 'setup');
  const [numbers, setNumbers] = useState([]);
  const [counts, setCounts] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [notice, setNotice] = useState('');
  useFocusZone(phase === 'running');
  const examUrl = `/${providerSlug}/${examSlug}`;

  async function start(filters, resumed = null) {
    setPhase('loading');
    setLoadError(null);
    setNotice('');
    try {
      const loaded = await loadNumbers(examSlug, filters, { verifiedOnly: scope });
      setNumbers(loaded);
      if (loaded.length === 0) {
        setNotice('No card matches these filters.');
        return setPhase('setup');
      }
      if (!resumed) {
        cardsStore.save(user.id, examSlug, { selected: filters, number: null, answered: false, counts: EMPTY_COUNTS });
        setSearchParams({ resume: '1' }, { replace: true });
      }
      return setPhase('running');
    } catch (error) {
      setLoadError(error);
      return setPhase('setup');
    }
  }

  // Coming back from editing a question continues the saved session.
  useEffect(() => {
    if (saved) start(saved.selected, saved);
  }, []);

  function remember(progress) {
    cardsStore.save(user.id, examSlug, { selected, ...progress });
  }

  function end(finalCounts) {
    cardsStore.clear(user.id, examSlug);
    setSearchParams({}, { replace: true });
    setCounts(finalCounts);
    studied.reload();
    setPhase('summary');
  }

  const ready = exam.data && studied.study;
  const available = exam.data
    ? exam.data.status_counts.Verified + (includeOwn ? exam.data.own_unverified_count : 0)
    : 0;
  return (
    <>
      <Breadcrumbs providerSlug={providerSlug} examSlug={examSlug} examCode={exam.data?.code} current="index cards" />
      <Status fetch={exam} />
      {!ready && !exam.error && <Status isLoading />}
      {ready && (
        <>
          <PageTitle to={examUrl}>Index cards · {exam.data.code}</PageTitle>
          {available === 0 && <p className="message">This exam has no verified questions yet.</p>}
          {available > 0 && phase === 'loading' && <Status isLoading />}
          {available > 0 && phase === 'setup' && (
            <>
              <Status error={loadError} />
              <CardSetup
                exam={exam.data}
                study={studied.study}
                selected={selected}
                onSelect={(key, values) => setSelected(current => ({ ...current, [key]: values }))}
                onStart={start}
                available={available}
                notice={notice}
              />
            </>
          )}
          {phase === 'running' && (
            <CardSession
              numbers={numbers}
              studied={studied}
              examUrl={examUrl}
              examSlug={examSlug}
              initial={saved}
              onProgress={remember}
              onEnd={end}
            />
          )}
          {phase === 'summary' && (
            <Summary
              counts={counts}
              numbers={numbers}
              boxes={studied.study.boxes}
              isRemembered={studied.study.tracking.cards}
              examUrl={examUrl}
              onAgain={() => setPhase('setup')}
            />
          )}
        </>
      )}
    </>
  );
}

export default function CardsMode() {
  const { providerSlug, examSlug } = useParams();
  return <CardsPage key={examSlug} providerSlug={providerSlug} examSlug={examSlug} />;
}
