const resolved = () => Promise.resolve();

/** The self-hosted edition: password sign-in handled by the backend, no analytics. */
export default {
  name: 'local',
  /** Set by an edition whose sign-in happens outside the app (see `external` in the README). */
  external: null,
  analytics: { trackPage: resolved, trackError: resolved, trackEvent: resolved },
};
