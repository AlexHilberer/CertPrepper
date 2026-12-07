import { useId } from 'react';

const WORD = 'CERTPREPPER';
const FONT = {
  C: ['.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.'],
  E: ['#####', '#....', '#....', '####.', '#....', '#....', '#####'],
  R: ['####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'],
  T: ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'],
  P: ['####.', '#...#', '#...#', '####.', '#....', '#....', '#....'],
};
const ADVANCE = 6;
const WIDTH = WORD.length * ADVANCE - 1;

// One path per letter: a square for every lit cell of the block font.
const LETTERS = [...WORD].map((ch, i) =>
  FONT[ch]
    .flatMap((row, y) => [...row].flatMap((cell, x) => (cell === '#' ? [`M${i * ADVANCE + x} ${y}h1v1h-1z`] : [])))
    .join(''),
);

/**
 * The CERTPREPPER word in a block-letter font, appearing letter by letter with a slow shimmer through the gradient.
 * `--gl-wbase` (when it starts) and `.is-arrived` are set by the caller; styles are in `brand-logo-generic.css`.
 */
export default function CertPrepperWord({ className = '', style }) {
  const grad = `gl-word-${useId().replace(/:/g, '')}`;
  return (
    <svg
      className={`gl-word ${className}`}
      style={style}
      viewBox={`0 0 ${WIDTH} 7`}
      aria-hidden="true"
      shapeRendering="crispEdges"
    >
      <defs>
        <linearGradient id={grad} gradientUnits="userSpaceOnUse" spreadMethod="repeat" x1="0" y1="0" x2={WIDTH} y2="0">
          <stop className="gl-stop-b" offset="0" />
          <stop className="gl-stop-a" offset="0.5" />
          <stop className="gl-stop-b" offset="1" />
          <animateTransform
            attributeName="gradientTransform"
            type="translate"
            from="0 0"
            to={`${WIDTH} 0`}
            dur="7s"
            begin="3s"
            repeatCount="indefinite"
          />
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
    </svg>
  );
}
