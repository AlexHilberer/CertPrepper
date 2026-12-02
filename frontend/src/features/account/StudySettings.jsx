import PageSizeSelect from '../../shared/ui/PageSizeSelect.jsx';
import { useState } from 'react';
import { useAuth } from '../../shared/session/auth.jsx';
import { PAGE_SIZES } from '../../shared/lib/pagination.js';
import StudyOptions from '../../domain/study/StudyOptions.jsx';
import HelpTip from '../../shared/ui/HelpTip.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import Switch from '../../shared/ui/Switch.jsx';
import { SOLUTIONS_HELP, VERIFIED_HELP } from '../../domain/study/studyHelp.js';
import { SETTINGS_HELP } from './settingsHelp.js';

const MODES = [
  { id: 'practice', label: 'Practice', icon: 'book', track: 'track_practice', help: 'trackPractice' },
  { id: 'exam', label: 'Exam', icon: 'clock', track: 'track_exam', help: 'trackExam' },
  { id: 'cards', label: 'Index cards', icon: 'cards', track: 'track_cards', help: 'trackCards' },
];

/** The settings of the three study modes: what is remembered and how each one starts. `save` writes preferences. */
export default function StudySettings({ save }) {
  const [active, setActive] = useState('practice');
  const preferences = useAuth().user.preferences;
  const mode = MODES.find(item => item.id === active);

  return (
    <section className="exam-panel settings-card settings-wide">
      <h2 className="panel-title">Study modes</h2>
      <p className="setting-hint">How each mode starts. You can still change them while you study.</p>
      <div className="mode-tabs" role="tablist" aria-label="Study mode">
        {MODES.map(item => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={active === item.id}
            className={`mode-tab ${active === item.id ? 'is-active' : ''}`}
            onClick={() => setActive(item.id)}
          >
            <Icon name={item.icon} />
            {item.label}
          </button>
        ))}
      </div>
      <div className="mode-settings" role="tabpanel">
        <div className="switch-row">
          <Switch checked={preferences[mode.track]} onChange={checked => save({ [mode.track]: checked })}>
            Remember my results
          </Switch>
          <HelpTip label={`remembering ${mode.label.toLowerCase()}`}>{SETTINGS_HELP[mode.help]}</HelpTip>
        </div>
        {mode.id === 'practice' && (
          <>
            <div className="setting-row">
              <span className="setting-label">Questions per page</span>
              <PageSizeSelect
                sizes={PAGE_SIZES}
                value={preferences.page_size}
                onChange={page_size => save({ page_size })}
                aria-label="Questions per page"
              />
            </div>
            <div className="setting-row">
              <Switch checked={preferences.verified_only} onChange={verified_only => save({ verified_only })}>
                Verified only
              </Switch>
              <HelpTip label="Verified only">{VERIFIED_HELP}</HelpTip>
            </div>
            <div className="setting-row">
              <Switch checked={preferences.reveal_solutions} onChange={reveal_solutions => save({ reveal_solutions })}>
                Show solutions immediately
              </Switch>
              <HelpTip label="Show solutions immediately">{SOLUTIONS_HELP}</HelpTip>
            </div>
          </>
        )}
        <StudyOptions key={mode.id} mode={mode.id} showAgain={false} />
      </div>
    </section>
  );
}
