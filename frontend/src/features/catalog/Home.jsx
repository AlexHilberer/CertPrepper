import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import { useAuth } from '../../shared/session/auth.jsx';
import NewProviderDialog from '../../domain/exam/NewProviderDialog.jsx';
import Notice from '../../shared/ui/Notice.jsx';
import ExamSearch from './ExamSearch.jsx';
import PinnedExams from './PinnedExams.jsx';
import QuickActions from './QuickActions.jsx';
import ProviderLogo from './ProviderLogo.jsx';
import HeroLogo from './HeroLogo.jsx';
import Status from '../../shared/ui/Status.jsx';
import { formatNumber } from '../../shared/lib/format.js';
import useFetch from '../../shared/hooks/useFetch.js';

export default function Home() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [isCreating, setIsCreating] = useState(false);
  const providers = useFetch(api.providers, []);
  const exams = useFetch(api.allExams, []);
  const questionTotal = providers.data?.reduce((total, provider) => total + provider.question_count, 0);

  return (
    <>
      <Notice />
      <section className="hero">
        <div className="hero-text">
          <h1>Find your exam</h1>
          <p>Search every provider, or pick one below</p>
          <ExamSearch exams={exams.data} />
          <QuickActions />
        </div>
        <HeroLogo />
      </section>

      <PinnedExams exams={exams.data} />

      <Status isLoading={false} error={exams.error} />
      {providers.data && (
        <section className="stats" aria-label="Statistics">
          <div>
            <strong>{exams.data ? formatNumber(exams.data.length) : '…'}</strong>
            <span>exams</span>
          </div>
          <div>
            <strong>{formatNumber(questionTotal)}</strong>
            <span>questions</span>
          </div>
          <div>
            <strong>{providers.data.length}</strong>
            <span>providers</span>
          </div>
        </section>
      )}

      <section className="section">
        <div className="section-heading">
          <h2 className="section-title">Exam providers</h2>
          {user.is_admin && (
            <button
              type="button"
              className="icon-button"
              onClick={() => setIsCreating(true)}
              aria-label="New provider"
              title="New provider"
            >
              +
            </button>
          )}
        </div>
        <Status fetch={providers} />
        {providers.data && (
          <div className="card-grid">
            {providers.data.map(provider => (
              <Link key={provider.slug} to={`/${provider.slug}`} className="card provider-card">
                <ProviderLogo provider={provider} />
                <span>
                  <span className="card-title">{provider.name}</span>
                  <span className="card-subtitle">
                    {provider.exam_count} exams · {formatNumber(provider.question_count)} questions
                  </span>
                </span>
              </Link>
            ))}
          </div>
        )}
      </section>
      {isCreating && (
        <NewProviderDialog onClose={() => setIsCreating(false)} onCreated={provider => navigate(`/${provider.slug}`)} />
      )}
    </>
  );
}
