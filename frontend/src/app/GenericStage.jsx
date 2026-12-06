import CertPrepperLogo from '../shared/ui/CertPrepperLogo.jsx';

const BOOT = ['exams loaded', 'questions indexed', 'study boxes sorted', 'verifier online'];

/**
 * The loading screen's scene for the generic brand: a few check lines run past and fade, the mark flickers into
 * place and the word types underneath. Only the mark flies to the start page hero.
 */
export default function GenericStage({ width }) {
  return (
    <div className="gl-stage" style={{ width }}>
      <div className="gl-markbox">
        <CertPrepperLogo className="pzl-logo" style={{ '--gl-base': '1.2s' }} />
        <div className="gl-boot gl-extra" aria-hidden="true">
          {BOOT.map((line, i) => (
            <div key={line} style={{ '--r': i }}>
              <span>✔</span> {line}
            </div>
          ))}
        </div>
      </div>
      <div className="gl-word gl-extra" aria-hidden="true">
        <span className="gl-typed">
          certprepper<em>:~$</em>
        </span>
        <i className="gl-caret" />
      </div>
    </div>
  );
}
