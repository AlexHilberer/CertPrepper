import CertPrepperLogo from './CertPrepperLogo.jsx';
import PrevisionzLogo from './PrevisionzLogo.jsx';

/** The generic CertPrepper brand is the default; the Previsionz logo needs `VITE_BRAND=previsionz`. */
export const isGenericBrand = import.meta.env.VITE_BRAND !== 'previsionz';

const BrandLogo = isGenericBrand ? CertPrepperLogo : PrevisionzLogo;

export default BrandLogo;
