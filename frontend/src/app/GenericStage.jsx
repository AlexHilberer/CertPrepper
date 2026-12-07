import { useId } from 'react';
import CertPrepperLogo from '../shared/ui/CertPrepperLogo.jsx';

const BOOT = ['exams loaded', 'questions indexed', 'study boxes sorted', 'verifier online'];
const WORD = 'CERTPREPPER';
const FONT = {
  C: ['.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.'],
  E: ['#####', '#....', '#....', '####.', '#....', '#....', '#####'],
  R: ['####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'],
  T: ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'],
  P: ['####.', '#...#', '#...#', '####.', '#....', '#....', '#....'],
};
const ADVANCE = 6;
const WORD_WIDTH = WORD.length * ADVANCE + 2;

// One path per letter: a square for every lit cell of the block font.
const LETTERS = [...WORD].map((ch, i) =>
  FONT[ch]
    .flatMap((row, y) => [...row].flatMap((cell, x) => (cell === '#' ? [`M${i * ADVANCE + x} ${y}h1v1h-1z`] : [])))
    .join(''),
);

/**
 * The loading screen's scene for the generic brand: a few check lines run past and fade, the mark draws itself and
 * the block-letter word appears letter by letter. Only the mark flies to the start page hero.
 */
export default function GenericStage({ width }) {
  const grad = `gl-word-${useId().replace(/:/g, '')}`;
  return (
    <div className="gl-stage" style={{ width }}>
      <div className="gl-markbox">
        <CertPrepperLogo className="pzl-logo" style={{ '--gl-base': '1.2s' }} />
        <div className="gl-boot gl-extra" aria-hidden="true">
          {BOOT.map((line, i) => (
            <div key={line} style={{ '--r': i }}>
              <span>✔</span> {line}
            </div>
          ))}
        </div>
      </div>
      <svg className="gl-word gl-extra" viewBox={`0 0 ${WORD_WIDTH} 7`} aria-hidden="true" shapeRendering="crispEdges">
        <defs>
          <linearGradient id={grad} gradientUnits="userSpaceOnUse" x1="0" y1="0" x2={WORD_WIDTH} y2="0">
            <stop className="gl-stop-a" offset="0" />
            <stop className="gl-stop-b" offset="1" />
          </linearGradient>
        </defs>
        {LETTERS.map((d, i) => (
          <path
            key={i}
            className="gl-wl"
            d={d}
            fill={`url(#${grad})`}
            stroke={`url(#${grad})`}
            strokeWidth="0.5"
            style={{ '--i': i }}
          />
        ))}
        <rect className="gl-wc" x={WORD_WIDTH - 1.5} y="0" width="1.5" height="7" fill={`url(#${grad})`} />
      </svg>
    </div>
  );
}
