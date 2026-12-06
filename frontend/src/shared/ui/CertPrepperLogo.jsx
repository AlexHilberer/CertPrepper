import { useId } from 'react';

const WORD = 'certprepper';
const ADVANCE = 17;
const WORD_X = 205;
const LINES = ['practice', 'index cards', 'mock exams'];

/**
 * The generic CertPrepper logo: a terminal window with a prompt ring and the typed word mark, as an inline SVG.
 * The animation lives in `styles/shared/brand-logo-generic.css` (classes `gl-*`), driven by the same
 * `--pzl-pace` and `.is-arrived` hooks as the Previsionz logo.
 */
export default function CertPrepperLogo({ className, style, ...rest }) {
  const uid = useId().replace(/:/g, '');
  const grad = `gl-grad-${uid}`;
  return (
    <svg className={className} style={style} viewBox="0 0 440 300" role="img" aria-label="CertPrepper" {...rest}>
      <defs>
        <linearGradient id={grad} gradientUnits="userSpaceOnUse" x1="60" y1="230" x2="180" y2="100">
          <stop className="gl-stop-a" offset="0" />
          <stop className="gl-stop-b" offset="1" />
        </linearGradient>
      </defs>

      <rect className="gl-frame" pathLength="1" x="4" y="4" width="432" height="292" rx="14" stroke={`url(#${grad})`} />
      <path className="gl-bar" d="M5 44H435" />
      <circle className="gl-dot gl-dot-1" cx="26" cy="24" r="5" />
      <circle className="gl-dot gl-dot-2" cx="46" cy="24" r="5" />
      <circle className="gl-dot gl-dot-3" cx="66" cy="24" r="5" />
      <text className="gl-title" x="220" y="28" textAnchor="middle">
        certprepper — start
      </text>

      <g className="gl-mark">
        <path className="gl-ring" pathLength="1" d="M163.7 132.3A58 58 0 1 0 163.7 203.7" stroke={`url(#${grad})`} />
        <path className="gl-chev" pathLength="1" d="M98 150L120 168L98 186" stroke={`url(#${grad})`} />
        <rect className="gl-under" x="128" y="182" width="22" height="7" rx="2" fill={`url(#${grad})`} />
      </g>

      <g className="gl-type">
        <rect className="gl-cursor" x={WORD_X} y="134" width="12" height="30" rx="2" />
      </g>
      {[...WORD].map((ch, i) => (
        <text key={i} className="gl-ch" x={WORD_X + i * ADVANCE} y="160" style={{ '--i': i }}>
          {ch}
        </text>
      ))}

      {LINES.map((line, i) => (
        <g key={line} className="gl-line" style={{ '--i': i }}>
          <text className="gl-tick" x={WORD_X} y={198 + i * 22}>
            ✔
          </text>
          <text className="gl-text" x={WORD_X + 20} y={198 + i * 22}>
            {line}
          </text>
        </g>
      ))}
    </svg>
  );
}
