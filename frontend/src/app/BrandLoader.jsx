import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import BrandLogo, { isGenericBrand } from '../shared/ui/BrandLogo.jsx';
import GenericStage, { GenericSync } from './GenericStage.jsx';
import {
  ARRIVED_EVENT,
  SKIPPED_EVENT,
  flipTransform,
  handoffTarget,
  setLoaderShown,
} from '../shared/ui/brandHandoff.js';

const SLOW_MS = 15_000;
const prefersReducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/**
 * Full-screen loading screen with the animated brand logo: shown while the app starts, kept until `ready`
 * is true and the intro animation has had its time (`minDuration`), then faded out and gone.
 * The logo is as wide as the screen allows and never taller than about half of it (phones in landscape).
 */
export default function BrandLoader({
  ready,
  minDuration = isGenericBrand ? 2600 : 2000,
  maxDuration = 65_000,
  exitDuration = 700,
  logoWidth = isGenericBrand ? 'min(64vw, 320px, 38vh)' : 'min(80vw, 480px, 80vh)',
}) {
  const [phase, setPhase] = useState('show'); // show -> exit -> gone
  const [isSlow, setIsSlow] = useState(false);
  const [minElapsed, setMinElapsed] = useState(false);
  const [timedOut, setTimedOut] = useState(false);
  const [exitMs] = useState(() => (prefersReducedMotion() ? 150 : exitDuration));
  const [isHandingOff, setIsHandingOff] = useState(false);
  const overlay = useRef(null);
  useState(() => setLoaderShown(true));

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

  // lock page scroll while the logo is shown alone (released as the exit starts, so the page has its final layout)
  useLayoutEffect(() => {
    if (phase !== 'show') return;
    const prev = document.documentElement.style.overflow;
    document.documentElement.style.overflow = 'hidden';
    return () => {
      document.documentElement.style.overflow = prev;
    };
  }, [phase === 'show']);

  // on the start page the logo flies to its spot in the hero instead of fading
  useLayoutEffect(() => {
    if (phase !== 'exit') return;
    const target = prefersReducedMotion() ? null : handoffTarget();
    const logoElement = overlay.current?.querySelector('.pzl-logo');
    if (!target || !logoElement) return;
    logoElement.style.transformOrigin = '0 0';
    logoElement.style.transform = flipTransform(logoElement.getBoundingClientRect(), target);
    setIsHandingOff(true);
  }, [phase]);

  useEffect(() => {
    if (phase !== 'gone') return;
    setLoaderShown(false);
    window.dispatchEvent(new Event(isHandingOff ? ARRIVED_EVENT : SKIPPED_EVENT));
  }, [phase]); // eslint-disable-line react-hooks/exhaustive-deps

  if (phase === 'gone') return null;

  return (
    <div
      ref={overlay}
      className={`pzl-overlay${phase === 'exit' ? (isHandingOff ? ' pzl-handoff' : ' pzl-exit') : ''}`}
      style={{ '--pzl-exit': `${exitMs}ms` }}
      role="status"
      aria-live="polite"
      aria-label="Loading CertPrepper"
    >
      {isGenericBrand ? (
        <GenericStage width={logoWidth} />
      ) : (
        <BrandLogo className="pzl-logo" style={{ width: logoWidth }} />
      )}

      {/* progress under the logo: an indeterminate bar, or the rsync-style line of the generic brand */}
      {isGenericBrand ? (
        <GenericSync />
      ) : (
        <div className="pzl-bar" style={{ width: logoWidth }}>
          <span />
        </div>
      )}
      {isSlow && <p className="pzl-note">Waking up the server…</p>}
    </div>
  );
}
