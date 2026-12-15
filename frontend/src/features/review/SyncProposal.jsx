import { proposalRows } from '../../domain/question/flags.js';

/** What the other system changed on a question, next to the text it has now. */
export default function SyncProposal({ question, proposal }) {
  const rows = proposalRows(question, proposal);
  return (
    <div className="sync-proposal">
      <p className="hint">The other system changed this question differently: {proposal.origin}.</p>
      {rows.length === 0 && <p className="hint">The proposal no longer differs from the question.</p>}
      {rows.map(row => (
        <div key={row.name} className="sync-proposal-row">
          <strong>{row.label}</strong>
          <div className="sync-proposal-pair">
            <pre className="sync-proposal-text">{row.current}</pre>
            <pre className="sync-proposal-text">{row.proposed}</pre>
          </div>
        </div>
      ))}
    </div>
  );
}
