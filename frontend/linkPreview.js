/** The Open Graph tags that give a shared link (Teams, Slack, mail) a title, a description and the logo image of the brand. */
export function previewTags({ brand, site }) {
  const image = `${(site || '').replace(/\/+$/, '')}/og-${brand === 'previsionz' ? 'previsionz' : 'generic'}.png`;
  const description = 'Prepare for your certification exams: practice questions, exam simulations and flash cards.';
  const meta = attrs => ({ tag: 'meta', attrs, injectTo: 'head' });
  return [
    meta({ name: 'description', content: description }),
    meta({ property: 'og:type', content: 'website' }),
    meta({ property: 'og:site_name', content: 'CertPrepper' }),
    meta({ property: 'og:title', content: 'CertPrepper' }),
    meta({ property: 'og:description', content: description }),
    meta({ property: 'og:image', content: image }),
    meta({ property: 'og:image:width', content: '1200' }),
    meta({ property: 'og:image:height', content: '630' }),
    meta({ property: 'og:image:alt', content: 'CertPrepper logo' }),
    meta({ name: 'twitter:card', content: 'summary_large_image' }),
  ];
}
