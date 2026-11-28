import { useEffect, useState } from 'react';
import PrevisionzLogo from '../shared/ui/PrevisionzLogo.jsx';

const SLOW_MS = 15_000;
const prefersReducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/**
 * Full-screen loading screen with the animated Previsionz logo: shown while the app starts, kept until `ready`
 * is true and the intro animation has had its time (`minDuration`), then faded out and gone.
 * The logo is as wide as the screen allows and never taller than about half of it (phones in landscape).
 */
export default function PrevisionzLoader({
  ready,
  minDuration = 2000,
  maxDuration = 65_000,
  exitDuration = 700,
  logoWidth = 'min(80vw, 480px, 80vh)',
}) {
  const [phase, setPhase] = useState('show'); // show -> exit -> gone
  const [isSlow, setIsSlow] = useState(false);
  const [minElapsed, setMinElapsed] = useState(false);
  const [timedOut, setTimedOut] = useState(false);
  const [exitMs] = useState(() => (prefersReducedMotion() ? 150 : exitDuration));

  // 2. minimum display time (shortened for reduced motion) + safety cap
  useEffect(() => {
    const min = setTimeout(
      () => setMinElapsed(true),
      prefersReducedMotion() ? Math.min(minDuration, 400) : minDuration,
    );
    const max = setTimeout(() => setTimedOut(true), maxDuration);
    const slow = setTimeout(() => setIsSlow(true), SLOW_MS);
    return () => {
      clearTimeout(min);
      clearTimeout(max);
      clearTimeout(slow);
    };
  }, [minDuration, maxDuration]);

  // 3. start exit once ready
  useEffect(() => {
    if (phase === 'show' && ((ready && minElapsed) || timedOut)) setPhase('exit');
  }, [phase, ready, minElapsed, timedOut]);

  // 4. unmount after the fade-out
  useEffect(() => {
    if (phase !== 'exit') return;
    const t = setTimeout(() => setPhase('gone'), exitMs);
    return () => clearTimeout(t);
  }, [phase, exitMs]);

  // lock page scroll while visible
  useEffect(() => {
    if (phase === 'gone') return;
    const prev = document.documentElement.style.overflow;
    document.documentElement.style.overflow = 'hidden';
    return () => {
      document.documentElement.style.overflow = prev;
    };
  }, [phase === 'gone']);

  if (phase === 'gone') return null;

  return (
    <div
      className={`pzl-overlay${phase === 'exit' ? ' pzl-exit' : ''}`}
      style={{ '--pzl-exit': `${exitMs}ms` }}
      role="status"
      aria-live="polite"
      aria-label="Loading CertPrepper"
    >
      <PrevisionzLogo className="pzl-logo" style={{ width: logoWidth }} />

      {/* indeterminate progress bar under the logo */}
      <div className="pzl-bar" style={{ width: logoWidth }}>
        <span />
      </div>
      {isSlow && <p className="pzl-note">Waking up the server…</p>}
    </div>
  );
}
