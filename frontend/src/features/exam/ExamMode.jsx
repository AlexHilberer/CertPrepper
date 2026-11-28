import { useNavigate, useParams } from 'react-router-dom';
import { api } from '../../shared/lib/api.js';
import Breadcrumbs from '../../shared/ui/Breadcrumbs.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import ExamResult from './ExamResult.jsx';
import ExamRunning from './ExamRunning.jsx';
import ExamSetup from './ExamSetup.jsx';
import { useAuth } from '../../shared/session/auth.jsx';
import AttemptHistory from '../../domain/exam/AttemptHistory.jsx';
import useAttempts from '../../domain/exam/useAttempts.js';
import SelfCheck from './SelfCheck.jsx';
import Status from '../../shared/ui/Status.jsx';
import useExamSession from './useExamSession.js';
import useFocusZone from '../../shared/hooks/useFocusZone.js';
import useFetch from '../../shared/hooks/useFetch.js';
import usePrimeOverview from '../../domain/study/usePrimeOverview.js';
import useStudy from '../../domain/study/useStudy.js';

function SetupHistory({ examSlug }) {
  const attempts = useAttempts(examSlug);
  return <AttemptHistory examSlug={examSlug} attempts={attempts} standalone />;
}

function ExamModePage({ providerSlug, examSlug }) {
  const includeUnverified = useAuth().user.preferences.unverified_exam;
  usePrimeOverview(examSlug, { parts: ['exam', 'study', 'attempts'], examVerifiedOnly: !includeUnverified });
  const exam = useFetch(() => api.exam(examSlug, { verifiedOnly: !includeUnverified }), [examSlug, includeUnverified]);
  const flow = useExamSession(examSlug);
  const studied = useStudy(examSlug);
  const { session, phase } = flow;
  useFocusZone(['running', 'overview', 'selfcheck'].includes(phase));
  const examUrl = `/${providerSlug}/${examSlug}`;
  const navigate = useNavigate();

  if (phase === 'running' || phase === 'overview') {
    return (
      <ExamRunning
        session={session}
        now={flow.now}
        actions={flow}
        studied={studied}
        onLeave={() => navigate(examUrl)}
      />
    );
  }
  if (phase === 'selfcheck') {
    return (
      <SelfCheck
        questions={session.questions}
        grades={session.selfGrades}
        onGrade={(number, value) => flow.update({ selfGrades: { ...session.selfGrades, [number]: value } })}
        onDone={() => flow.update({ phase: 'result' })}
      />
    );
  }
  if (phase === 'result')
    return (
      <ExamResult
        session={session}
        examSlug={examSlug}
        backUrl={examUrl}
        onRetry={flow.discard}
        attempt={flow.attempt}
        studied={studied}
      />
    );

  return (
    <>
      <Breadcrumbs providerSlug={providerSlug} examSlug={examSlug} examCode={exam.data?.code} current="exam" />
      <Status fetch={exam} />
      {exam.data && (
        <>
          <PageTitle to={examUrl}>Exam mode · {exam.data.code}</PageTitle>
          {exam.data.status_counts.Verified + (includeUnverified ? exam.data.status_counts.Unverified : 0) === 0 ? (
            <p className="message">This exam has no verified questions yet.</p>
          ) : (
            <>
              <ExamSetup exam={exam.data} study={studied.study} onStarted={flow.start} />
              <SetupHistory examSlug={examSlug} />
            </>
          )}
        </>
      )}
    </>
  );
}

export default function ExamMode() {
  const { providerSlug, examSlug } = useParams();
  return <ExamModePage key={examSlug} providerSlug={providerSlug} examSlug={examSlug} />;
}
