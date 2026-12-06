import { useId } from 'react';

const WORD = 'CertPrepper';
const TAIL = ':~$';
const SIZE = 44;
const ADVANCE = SIZE * 0.6;
const LEFT = 35;
const COMMENT = '# practice · review · pass';

/**
 * The generic CertPrepper logo: the app bar's `CertPrepper:~$` as a large typed word mark with a cursor, a
 * gradient rule and a comment line, as an inline SVG. The animation lives in `styles/shared/brand-logo-generic.css`
 * (classes `gl-*`), driven by the same `--pzl-pace` and `.is-arrived` hooks as the Previsionz logo.
 */
export default function CertPrepperLogo({ className, style, ...rest }) {
  const uid = useId().replace(/:/g, '');
  const grad = `gl-grad-${uid}`;
  const chars = [...(WORD + TAIL)];
  const tailX = LEFT + WORD.length * ADVANCE;
  const endX = LEFT + chars.length * ADVANCE;
  return (
    <svg className={className} style={style} viewBox="0 0 440 200" role="img" aria-label="CertPrepper" {...rest}>
      <defs>
        <linearGradient id={grad} gradientUnits="userSpaceOnUse" x1={LEFT} y1="0" x2={endX} y2="0">
          <stop className="gl-stop-a" offset="0" />
          <stop className="gl-stop-b" offset="1" />
        </linearGradient>
        <linearGradient id={`${grad}-tail`} gradientUnits="userSpaceOnUse" x1={tailX} y1="0" x2={endX} y2="0">
          <stop className="gl-stop-a" offset="0" />
          <stop className="gl-stop-c" offset="1" />
        </linearGradient>
      </defs>

      <g className="gl-type">
        <rect className="gl-cursor" x={LEFT} y="76" width="22" height="52" rx="3" fill={`url(#${grad})`} />
      </g>
      {chars.map((ch, i) => (
        <text
          key={i}
          className={i < WORD.length ? 'gl-ch' : 'gl-ch gl-tail'}
          x={LEFT + i * ADVANCE}
          y="120"
          style={{ '--i': i }}
          fill={i < WORD.length ? undefined : `url(#${grad}-tail)`}
        >
          {ch}
        </text>
      ))}

      <path className="gl-rule" pathLength="1" d={`M${LEFT} 148H${endX}`} stroke={`url(#${grad})`} />
      <text className="gl-comment" x={LEFT} y="178">
        {COMMENT}
      </text>
    </svg>
  );
}
