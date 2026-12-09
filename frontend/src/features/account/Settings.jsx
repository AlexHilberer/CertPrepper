import { useState } from 'react';
import { useAuth } from '../../shared/session/auth.jsx';
import { edition } from '../../shared/edition/index.js';
import useAction from '../../shared/hooks/useAction.js';
import Segmented from '../../shared/ui/Segmented.jsx';
import useTheme from '../../shared/hooks/useTheme.js';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import StudySettings from './StudySettings.jsx';
import ConnectedAssistants from './ConnectedAssistants.jsx';

export default function Settings() {
  const { user, authMode, savePreferences } = useAuth();
  const { choice: themeChoice, select: selectTheme } = useTheme();
  const [isSaved, setIsSaved] = useState(false);
  const saving = useAction({ label: 'Saving the settings', success: 'Settings saved.' }, savePreferences);

  async function save(changes) {
    setIsSaved(false);
    setIsSaved(await saving.run(changes));
  }

  return (
    <>
      <PageTitle>Settings</PageTitle>
      <div className="page-heading">
        <p className="editor-intro">Your defaults are saved to your account and used everywhere.</p>
        <span className="settings-status" role="status">
          {saving.isBusy ? 'Saving…' : saving.error ? saving.error.message : isSaved ? 'Saved' : ''}
        </span>
      </div>
      <StudySettings save={save} />
      <div className="settings-grid">
        <section className="exam-panel settings-card">
          <h2 className="panel-title">Appearance</h2>
          <p className="setting-hint">
            Auto follows the light or dark setting of your browser or system. The Dark and Light buttons at the top of
            every page set it to one of them.
          </p>
          <Segmented
            label="Color theme"
            options={[
              ['auto', 'Auto'],
              ['dark', 'Dark'],
              ['light', 'Light'],
            ]}
            value={themeChoice}
            onChange={selectTheme}
          />
        </section>
        <ConnectedAssistants />
        <section className="exam-panel settings-card">
          <h2 className="panel-title">Account</h2>
          <p className="setting-hint">
            Signed in as <strong>{user.display_name}</strong>
            {user.display_name !== user.username && ` (${user.username})`}, {user.role}.
            {edition.external && edition.external.mode === authMode && ` ${edition.external.accountNote}`}
            {authMode === 'authentik' && ' Your profile and password are managed in Authentik.'}
          </p>
        </section>
      </div>
    </>
  );
}
