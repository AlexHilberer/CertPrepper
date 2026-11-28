import { useEffect } from 'react';
import { enterFocusZone } from './focusZone.js';

/** While `isActive`, the page is a learning page: the dark theme drops its loud effects (`data-zone="focus"`). */
export default function useFocusZone(isActive = true) {
  useEffect(() => (isActive ? enterFocusZone(document.documentElement) : undefined), [isActive]);
}
