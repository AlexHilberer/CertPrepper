import { useId } from 'react';

const SIZE = 34;
const A = [SIZE * 0.16, SIZE * 0.1];
const B = [SIZE * 0.62, SIZE * 0.5];
const C = [SIZE * 0.16, SIZE * 0.9];
const THICKNESS = SIZE * 0.085;

function distanceToSegment(px, py, [ax, ay], [bx, by]) {
  const dx = bx - ax;
  const dy = by - ay;
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)));
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
}

const isBar = (x, y) => x >= SIZE * 0.66 && x <= SIZE * 0.98 && y >= SIZE * 0.82 && y <= SIZE * 0.93;
const isLit = (x, y) =>
  Math.min(distanceToSegment(x, y, A, B), distanceToSegment(x, y, B, C)) < THICKNESS || isBar(x, y);

// The mark as pixels, computed once: a prompt chevron and a cursor bar.
const PIXELS = [];
for (let y = 0; y < SIZE; y++) {
  for (let x = 0; x < SIZE; x++) {
    if (!isLit(x + 0.5, y + 0.5)) continue;
    const noise = ((x * 73856093) ^ (y * 19349663)) % 100;
    PIXELS.push({
      x,
      y,
      bar: isBar(x + 0.5, y + 0.5),
      delay: (x / SIZE) * 0.55 + (y / SIZE) * 0.25 + (noise / 100) * 0.2,
    });
  }
}

/**
 * The generic CertPrepper mark: a prompt chevron with a cursor bar, drawn from pixels that flicker into place.
 * The animation lives in `styles/shared/brand-logo-generic.css` (classes `gl-*`), driven by `--pzl-pace`,
 * `--gl-base` (when it starts) and `.is-arrived`, like the Previsionz logo.
 */
export default function CertPrepperLogo({ className, style, ...rest }) {
  const grad = `gl-grad-${useId().replace(/:/g, '')}`;
  return (
    <svg
      className={`gl-mark ${className ?? ''}`}
      style={style}
      viewBox={`0 0 ${SIZE} ${SIZE}`}
      role="img"
      aria-label="CertPrepper"
      shapeRendering="crispEdges"
      {...rest}
    >
      <defs>
        <linearGradient id={grad} gradientUnits="userSpaceOnUse" x1="4" y1="30" x2="30" y2="4">
          <stop className="gl-stop-a" offset="0" />
          <stop className="gl-stop-b" offset="1" />
        </linearGradient>
      </defs>
      <g fill={`url(#${grad})`}>
        {PIXELS.map(p => (
          <rect
            key={`${p.x}-${p.y}`}
            className={p.bar ? 'gl-px gl-cur' : 'gl-px'}
            x={p.x}
            y={p.y}
            width="1.03"
            height="1.03"
            style={{ '--d': p.delay }}
          />
        ))}
      </g>
    </svg>
  );
}
