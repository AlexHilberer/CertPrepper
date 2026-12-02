import { Link } from 'react-router-dom';
import { knownExamCode } from '../lib/examCodes.js';

/** Providers / provider / exam / current page; the last given level is plain text. */
/** The exam shows as its code, never as its slug, so the level is left out until the code is known. */
export default function Breadcrumbs({ providerSlug, examSlug, examCode, current }) {
  const code = examCode ?? knownExamCode(examSlug);
  return (
    <nav className="breadcrumbs" aria-label="Breadcrumb">
      <Link to="/">Providers</Link>
      {providerSlug && (
        <>
          {' '}
          /{' '}
          {examSlug ? (
            <Link to={`/${providerSlug}`} className="capitalize">
              {providerSlug}
            </Link>
          ) : (
            <span className="capitalize">{providerSlug}</span>
          )}
        </>
      )}
      {examSlug && code && <> / {current ? <Link to={`/${providerSlug}/${examSlug}`}>{code}</Link> : code}</>}
      {current && <> / {current}</>}
    </nav>
  );
}
