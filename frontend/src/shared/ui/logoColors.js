const WHITE_CONTRAST = 3.4;
const MAX_LUMINANCE = 1.05 / WHITE_CONTRAST - 0.05;
// The logo's deep blue: mixing towards it keeps the colours vivid instead of turning them grey.
const DEEP = [21, 89, 214];

const channel = value => {
  const c = value / 255;
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};
const luminance = ([r, g, b]) => 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
const toHex = rgb => `#${rgb.map(value => Math.round(value).toString(16).padStart(2, '0')).join('')}`;

/** The colour moved towards the logo's deep blue just enough to stand out on white (contrast >= 3.4, enough for a large logo); dark ones stay. */
export function forLight(hex) {
  let rgb = [1, 3, 5].map(index => parseInt(hex.slice(index, index + 2), 16));
  while (luminance(rgb) > MAX_LUMINANCE) rgb = rgb.map((value, index) => value + (DEEP[index] - value) * 0.06);
  return toHex(rgb);
}

export const contrastOnWhite = hex =>
  1.05 / (luminance([1, 3, 5].map(index => parseInt(hex.slice(index, index + 2), 16))) + 0.05);
