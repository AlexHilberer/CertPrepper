import CertPrepperLogo from '../shared/ui/CertPrepperLogo.jsx';
import CertPrepperWord from '../shared/ui/CertPrepperWord.jsx';

/**
 * The loading screen's scene for the generic brand: the mark draws itself and the block-letter word appears under it.
 * The whole stage (`pzl-logo`) flies to the start page hero, which lays out the same two parts.
 */
const FILES = ['exams/az-900.json', 'questions/set-12.json', 'study/boxes.json'];
const BLOCKS = '█'.repeat(16);

/** The rsync-style line under the stage: the file being synced and a bar that fills. */
export function GenericSync() {
  return (
    <div className="pzl-sync" aria-hidden="true">
      <span className="gl-names">
        {FILES.map(file => (
          <span key={file}>
            syncing <b>{file}</b>
          </span>
        ))}
      </span>
      <span className="gl-meter">
        <span className="gl-track">
          [<span className="gl-bar-fill">{BLOCKS}</span>
        </span>
        <span className="gl-pct" />
      </span>
    </div>
  );
}

export default function GenericStage({ width }) {
  return (
    <div className="gl-stage pzl-logo" style={{ width }}>
      <CertPrepperLogo />
      <CertPrepperWord className="gl-under" />
    </div>
  );
}
