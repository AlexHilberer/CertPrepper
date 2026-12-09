import { edition } from '../edition/index.js';

/** Page views, events and errors go to the edition's analytics (none in the self-hosted edition). */
export const analytics = edition.analytics;
