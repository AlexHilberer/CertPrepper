import { useEffect } from 'react';
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { analytics } from '../shared/lib/usageEvents.js';
import { useAuth } from '../shared/session/auth.jsx';
import { useStartDataReady } from '../shared/session/bootData.js';
import Banners from './Banners.jsx';
import ErrorBoundary from '../shared/ui/ErrorBoundary.jsx';
import Status from '../shared/ui/Status.jsx';
import UserMenu from './UserMenu.jsx';
import BrandLoader from './BrandLoader.jsx';
import { loaderReady } from './loaderReady.js';
import ThemeToggle from './ThemeToggle.jsx';
import Admin from '../features/admin/Admin.jsx';
import Home from '../features/catalog/Home.jsx';
import ImportJob from '../features/imports/ImportJob.jsx';
import Imports from '../features/imports/Imports.jsx';
import ExamList from '../features/catalog/ExamList.jsx';
import ExamLanding from '../features/catalog/ExamLanding.jsx';
import ExamMode from '../features/exam/ExamMode.jsx';
import CardsMode from '../features/cards/CardsMode.jsx';
import Statistics from '../features/statistics/Statistics.jsx';
import ExamRunner from '../features/practice/ExamRunner.jsx';
import Login from '../features/account/Login.jsx';
import MyFlags from '../features/review/MyFlags.jsx';
import FlagDetail from '../features/review/FlagDetail.jsx';
import ExamMaintenance from '../features/review/ExamMaintenance.jsx';
import QuestionEditor from '../features/editor/QuestionEditor.jsx';
import Settings from '../features/account/Settings.jsx';
import VoicePractice from '../features/voice/VoicePractice.jsx';

export default function App() {
  const { user, isSettled, showsLoader } = useAuth();
  const { pathname } = useLocation();
  const startDataReady = useStartDataReady(pathname === '/' && showsLoader);
  useEffect(() => {
    analytics.trackPage(pathname);
  }, [pathname]);
  return (
    <>
      {showsLoader && <BrandLoader ready={loaderReady({ isSettled, pathname, startDataReady })} />}
      <header className="app-bar">
        <Link to="/" className="brand">
          CertPrepper
        </Link>
        <ThemeToggle />
      </header>
      <main className="page">
        {user === undefined && showsLoader && <Status isLoading />}
        {user === null && <Login />}
        {user && (
          <ErrorBoundary resetKey={pathname}>
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/:providerSlug" element={<ExamList />} />
              <Route path="/:providerSlug/:examSlug" element={<ExamLanding />} />
              <Route path="/:providerSlug/:examSlug/questions" element={<ExamRunner />} />
              <Route path="/:providerSlug/:examSlug/exam" element={<ExamMode />} />
              <Route path="/:providerSlug/:examSlug/cards" element={<CardsMode />} />
              <Route path="/:providerSlug/:examSlug/statistics" element={<Statistics />} />
              <Route path="/:providerSlug/:examSlug/new" element={<QuestionEditor />} />
              <Route path="/:providerSlug/:examSlug/questions/:questionId/edit" element={<QuestionEditor />} />
              <Route path="/import" element={<Imports />} />
              <Route path="/import/:jobId" element={<ImportJob />} />
              <Route path="/review" element={<ExamMaintenance />} />
              <Route path="/flags" element={<MyFlags />} />
              <Route path="/flags/:examSlug/:flagId" element={<FlagDetail />} />
              <Route path="/settings" element={<Settings />} />
              <Route
                path="/admin"
                element={user.is_admin ? <Admin /> : <p className="message">Only admins can open the admin page.</p>}
              />
              <Route
                path="/voice"
                element={
                  user.is_admin ? <VoicePractice /> : <p className="message">Only admins can open voice practice.</p>
                }
              />
              <Route path="/panel" element={<Navigate to="/admin" replace />} />
              <Route path="*" element={<p className="message">Page not found.</p>} />
            </Routes>
          </ErrorBoundary>
        )}
      </main>
      <Banners />
      {user && <UserMenu />}
    </>
  );
}
