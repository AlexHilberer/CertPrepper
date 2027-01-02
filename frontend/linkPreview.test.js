import { describe, expect, it } from 'vitest';
import { previewTags } from './linkPreview.js';

const content = (tags, key) => tags.find(tag => tag.attrs.property === key || tag.attrs.name === key).attrs.content;

describe('previewTags', () => {
  it('points the image at the generic logo by default', () => {
    expect(content(previewTags({}), 'og:image')).toBe('/og-generic.png');
  });

  it('uses the Previsionz image for that brand and an absolute address for a site URL', () => {
    const tags = previewTags({ brand: 'previsionz', site: 'https://example.org/' });
    expect(content(tags, 'og:image')).toBe('https://example.org/og-previsionz.png');
  });

  it('names the product and asks for a large card', () => {
    const tags = previewTags({});
    expect([content(tags, 'og:title'), content(tags, 'twitter:card')]).toEqual(['CertPrepper', 'summary_large_image']);
  });
});
