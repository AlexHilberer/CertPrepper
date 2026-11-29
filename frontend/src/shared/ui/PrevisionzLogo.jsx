import { useId } from 'react';
import { forLight } from './logoColors.js';
import logo from './previsionzLogoData.js';

/**
 * The animated Previsionz logo (eye, brain, word mark, tagline) as an inline SVG. The animation lives in
 * `styles/shared/brand-logo.css` (classes `pzl-*`); the loading screen and the start page hero use it.
 */
export default function PrevisionzLogo({ className, style, ...rest }) {
  // unique ids so several instances never clash
  const uid = useId().replace(/:/g, '');
  const id = name => `${name}-${uid}`;
  const { width: W, height: H, gradients, brainBox, wordBox } = logo;

  return (
    <svg
      className={className}
      style={{ '--pzl-tag-light': logo.tagColor, ...style }}
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label="Previsionz - Data Driven Decisions"
      {...rest}
    >
      <defs>
        {Object.entries(gradients).map(([name, g]) => (
          <linearGradient
            key={name}
            id={id(name)}
            gradientUnits="userSpaceOnUse"
            x1={g.x1}
            y1={g.y1}
            x2={g.x2}
            y2={g.y2}
          >
            {g.stops.map(([offset, color]) => (
              <stop
                key={offset}
                className="pzl-stop"
                offset={offset}
                stopColor={color}
                style={{ '--pzl-light': forLight(color) }}
              />
            ))}
          </linearGradient>
        ))}
        <linearGradient id={id('gScan')} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#d8f6ff" stopOpacity="0" />
          <stop offset=".5" stopColor="#d8f6ff" stopOpacity=".85" />
          <stop offset="1" stopColor="#d8f6ff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={id('gSheen')} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#fff" stopOpacity="0" />
          <stop offset=".5" stopColor="#fff" stopOpacity=".5" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <clipPath id={id('brainClip')}>
          {logo.brain.map((d, i) => (
            <path key={i} d={d} />
          ))}
        </clipPath>
        <clipPath id={id('wordClip')}>
          {logo.word.map((d, i) => (
            <path key={i} d={d} />
          ))}
        </clipPath>
      </defs>

      {/* eye */}
      <g className="pzl-eye">
        <path
          className="pzl-lid"
          pathLength="1"
          d={logo.lidUpper}
          fill={`url(#${id('gUp')})`}
          stroke={`url(#${id('gUp')})`}
        />
        <path
          className="pzl-lid pzl-lid-lo"
          pathLength="1"
          d={logo.lidLower}
          fill={`url(#${id('gLo')})`}
          stroke={`url(#${id('gLo')})`}
        />
      </g>

      {/* brain: circuit traces pop in centre-out */}
      <g fill={`url(#${id('gBrain')})`}>
        {logo.brain.map((d, i) => (
          <path key={i} className="pzl-bp" d={d} style={{ '--i': i, '--t': ((i * 0.37) % 1).toFixed(2) }} />
        ))}
      </g>
      <g clipPath={`url(#${id('brainClip')})`}>
        <rect
          className="pzl-scan"
          x={brainBox.x}
          y={brainBox.y}
          width="50"
          height={brainBox.h}
          fill={`url(#${id('gScan')})`}
          style={{ '--travel': `${brainBox.travel}px` }}
        />
      </g>

      {/* wordmark */}
      <g fill={`url(#${id('gWord')})`}>
        {logo.word.map((d, i) => (
          <path key={i} className="pzl-ltr" d={d} style={{ '--i': i }} />
        ))}
      </g>
      <g clipPath={`url(#${id('wordClip')})`}>
        <rect
          className="pzl-sheen"
          x="-200"
          y={wordBox.y}
          width="200"
          height={wordBox.h}
          fill={`url(#${id('gSheen')})`}
          style={{ '--travel': `${W + 400}px` }}
        />
      </g>

      {/* tagline */}
      <g className="pzl-tagline">
        {logo.tagline.map((d, i) => (
          <path key={i} className="pzl-tl" d={d} style={{ '--i': i }} />
        ))}
      </g>
    </svg>
  );
}
