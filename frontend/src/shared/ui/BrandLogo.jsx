import CertPrepperLogo from './CertPrepperLogo.jsx';
import PrevisionzLogo from './PrevisionzLogo.jsx';

/** The logo of this build: the generic CertPrepper one with `VITE_BRAND=generic`, otherwise Previsionz. */
const BrandLogo = import.meta.env.VITE_BRAND === 'generic' ? CertPrepperLogo : PrevisionzLogo;

export default BrandLogo;
