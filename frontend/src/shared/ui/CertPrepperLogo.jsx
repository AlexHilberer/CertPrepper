import { useId } from 'react';

const CHEVRON = 'M7 5.5L21.5 17L7 28.5';

/**
 * The generic CertPrepper mark: a prompt chevron that draws itself with a light running along it and a cursor bar that slides in, as an inline SVG.
 * The animation lives in `styles/shared/brand-logo-generic.css` (classes `gl-*`), driven by `--pzl-pace`,
 * `--gl-base` (when it starts) and `.is-arrived`, like the Previsionz logo.
 */
export default function CertPrepperLogo({ className, style, ...rest }) {
  const grad = `gl-grad-${useId().replace(/:/g, '')}`;
  return (
    <svg
      className={`gl-mark ${className ?? ''}`}
      style={style}
      viewBox="1 1 33 33"
      role="img"
      aria-label="CertPrepper"
      {...rest}
    >
      <defs>
        <linearGradient id={grad} gradientUnits="userSpaceOnUse" x1="4" y1="31" x2="26" y2="4">
          <stop className="gl-stop-a" offset="0" />
          <stop className="gl-stop-b" offset="1" />
        </linearGradient>
      </defs>
      <path className="gl-chev" pathLength="1" d={CHEVRON} stroke={`url(#${grad})`} />
      <path className="gl-comet" pathLength="1" d={CHEVRON} />
      <rect className="gl-cur" x="23" y="26.5" width="10" height="4" rx="2" fill={`url(#${grad})`} />
    </svg>
  );
}
