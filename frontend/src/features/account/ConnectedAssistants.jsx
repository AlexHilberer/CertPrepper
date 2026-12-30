import { useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { analytics } from '../../shared/lib/usageEvents.js';
import useFetch from '../../shared/hooks/useFetch.js';
import ConfirmDialog from '../../shared/ui/ConfirmDialog.jsx';
import Status from '../../shared/ui/Status.jsx';
import { formatDate } from '../../shared/lib/format.js';

export default function ConnectedAssistants() {
  const assistants = useFetch(() => api.assistants(), []);
  const [disconnecting, setDisconnecting] = useState(null);
  const { data } = assistants;
  if (assistants.error) return <Status fetch={assistants} />;
  if (!data?.url) return null;

  return (
    <section className="exam-panel settings-card">
      <h2 className="panel-title">Assistants</h2>
      <p className="setting-hint">
        Practise in a chat with any assistant that supports MCP connectors (Claude, ChatGPT and others). Add this
        address as a custom connector and sign in when asked. Your progress is shared with the web app.
      </p>
      <input
        className="copy-field"
        readOnly
        value={data.url}
        aria-label="Connector address"
        onFocus={event => event.target.select()}
      />
      {data.connections.length > 0 && (
        <ul className="plain-list">
          {data.connections.map(item => (
            <li key={item.id} className="setting-row">
              <span>
                <strong>{item.name}</strong>
                <br />
                <span className="hint">Last active {formatDate(new Date(item.connected_at * 1000).toISOString())}</span>
              </span>
              <button type="button" className="button button-text is-danger" onClick={() => setDisconnecting(item)}>
                Disconnect
              </button>
            </li>
          ))}
        </ul>
      )}
      {disconnecting && (
        <ConfirmDialog
          title={`Disconnect ${disconnecting.name}?`}
          message="It can no longer practice for you until you connect it again."
          confirmLabel="Disconnect"
          onConfirm={async () => {
            await api.disconnectAssistant(disconnecting.id);
            analytics.trackEvent('assistant_disconnected');
            assistants.reload();
          }}
          onClose={() => setDisconnecting(null)}
        />
      )}
    </section>
  );
}
