import CertPrepperLogo from './CertPrepperLogo.jsx';
import PrevisionzLogo from './PrevisionzLogo.jsx';

/** Whether this build shows the generic CertPrepper brand (`VITE_BRAND=generic`) instead of Previsionz. */
export const isGenericBrand = import.meta.env.VITE_BRAND === 'generic';

const BrandLogo = isGenericBrand ? CertPrepperLogo : PrevisionzLogo;

export default BrandLogo;
