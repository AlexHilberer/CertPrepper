import { useEffect, useState } from 'react';
import BrandLogo, { isGenericBrand } from '../../shared/ui/BrandLogo.jsx';
import CertPrepperWord from '../../shared/ui/CertPrepperWord.jsx';
import { ARRIVED_EVENT, SKIPPED_EVENT, isLoaderShown } from '../../shared/ui/brandHandoff.js';

/**
 * The brand logo beside the start page heading. While the loading screen is up it waits hidden: the
 * loader's logo flies here and this one takes over without a second intro; otherwise it draws itself in.
 */
export default function HeroLogo() {
  const [state, setState] = useState(() => (isLoaderShown() ? 'awaiting' : 'intro'));

  useEffect(() => {
    if (state !== 'awaiting') return undefined;
    const arrive = () => setState('arrived');
    const skip = () => setState('intro');
    window.addEventListener(ARRIVED_EVENT, arrive);
    window.addEventListener(SKIPPED_EVENT, skip);
    return () => {
      window.removeEventListener(ARRIVED_EVENT, arrive);
      window.removeEventListener(SKIPPED_EVENT, skip);
    };
  }, [state]);

  return (
    <div className="hero-art" data-brand-target aria-hidden="true">
      <BrandLogo className={`hero-logo is-${state}`} />
      {isGenericBrand && <CertPrepperWord className={`hero-word is-${state}`} />}
    </div>
  );
}
