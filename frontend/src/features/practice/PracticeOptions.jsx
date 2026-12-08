import { analytics } from '../../shared/lib/usageEvents.js';
import usePopover from '../../shared/hooks/usePopover.js';
import { activeOptionCount, newSeed } from './preferences.js';
import FilterMenu from '../../domain/study/FilterMenu.jsx';
import HelpTip from '../../shared/ui/HelpTip.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import Switch from '../../shared/ui/Switch.jsx';
import { NUMBER_HELP, OWN_UNVERIFIED_HELP, SOLUTIONS_HELP, VERIFIED_HELP } from '../../domain/study/studyHelp.js';

function ShuffleSetting({ name, label, help, againLabel, value, onShuffle }) {
  return (
    <>
      <div className="setting-row">
        <Switch checked={Boolean(value)} onChange={isOn => onShuffle(name, isOn)}>
          {label}
        </Switch>
        <HelpTip label={label}>{help}</HelpTip>
      </div>
      {value && (
        <button type="button" className="button button-text settings-again" onClick={() => onShuffle(name, true, true)}>
          <Icon name="swap" />
          {againLabel}
        </button>
      )}
    </>
  );
}

/**
 * One menu for everything that shapes the practice list: filter, retired, verified, solutions, and
 * the two shuffles (question order, answer options).
 */
export default function PracticeOptions({
  groups,
  filters,
  retired,
  retiredCount,
  isVerifiedOnly,
  isOwnUnverified,
  isRevealed,
  random,
  mix,
  onChange,
  onRemember,
  onRevealChange,
  showNumber,
  onNumberChange,
}) {
  const { isOpen, toggle, container } = usePopover();
  const active = activeOptionCount({ filters, retired, isVerifiedOnly, isOwnUnverified, isRevealed, random, mix });
  const shuffle = (key, isOn, isAgain = false) => {
    if (isOn && !isAgain) analytics.trackEvent(key === 'random' ? 'random_practice_started' : 'mixed_practice_started');
    const seed = isOn ? newSeed() : '';
    onChange({ [key]: seed });
    onRemember(`${key}_practice`, seed);
  };

  return (
    <div className="practice-options" ref={container}>
      <button
        type="button"
        className={`button button-text ${active ? 'is-active' : ''}`}
        onClick={toggle}
        aria-expanded={isOpen}
        aria-haspopup="true"
      >
        <Icon name="sliders" />
        Practice settings
      </button>
      {isOpen && (
        <div className="practice-options-panel" role="group" aria-label="Practice settings">
          <h3 className="settings-title">Practice settings</h3>
          <section className="settings-group" aria-label="Which questions">
            <h4 className="settings-group-title">Which questions</h4>
            {groups?.length > 0 && (
              <div className="setting-block">
                <HelpTip label="Filter">
                  Show only questions of the chosen areas, contexts (case studies, scenarios, standalone) or question
                  types (multiple choice, dropdown, Yes / No and so on). The number next to each choice is how many
                  questions it holds.
                </HelpTip>
                <FilterMenu
                  groups={groups}
                  selected={filters}
                  onChange={(key, values) => onChange({ filters: { ...filters, [key]: values } })}
                />
              </div>
            )}
            {(retiredCount > 0 || retired !== 'hide') && (
              <div className="setting-block">
                <HelpTip label="Retired questions">
                  Retired questions are no longer valid, for example because the exam changed. They are hidden by
                  default; show them with the rest or practise only those.
                </HelpTip>
                <label className="field">
                  Retired questions
                  <select value={retired} onChange={event => onChange({ retired: event.target.value })}>
                    <option value="hide">Hide</option>
                    <option value="show">Show with the rest ({retiredCount})</option>
                    <option value="only">Only retired ({retiredCount})</option>
                  </select>
                </label>
              </div>
            )}
            <div className="setting-row">
              <Switch checked={isVerifiedOnly} onChange={verifiedOnly => onChange({ verifiedOnly })}>
                Verified only
              </Switch>
              <HelpTip label="Verified only">{VERIFIED_HELP}</HelpTip>
            </div>
            <div className="setting-row">
              <Switch
                checked={isOwnUnverified}
                disabled={!isVerifiedOnly}
                onChange={ownUnverified => onChange({ ownUnverified })}
              >
                Include unverified by me
              </Switch>
              <HelpTip label="Include unverified by me">{OWN_UNVERIFIED_HELP}</HelpTip>
            </div>
          </section>
          <section className="settings-group" aria-label="Order">
            <h4 className="settings-group-title">Order</h4>
            <ShuffleSetting
              name="random"
              label="Random question order"
              help="Go through the questions in a random order instead of by number. The order stays the same while you page, until you shuffle again."
              againLabel="Shuffle again"
              value={random}
              onShuffle={shuffle}
            />
            <ShuffleSetting
              name="mix"
              label="Mix answer options"
              help="Shuffle the answer options of each question where their order means nothing, so you learn the answer and not its position. Your answers are still saved, by the option you picked, not by its position."
              againLabel="Mix again"
              value={mix}
              onShuffle={shuffle}
            />
          </section>
          <section className="settings-group" aria-label="Answers">
            <h4 className="settings-group-title">Answers</h4>
            <div className="setting-row">
              <Switch checked={isRevealed} onChange={onRevealChange}>
                Show solutions immediately
              </Switch>
              <HelpTip label="Show solutions immediately">{SOLUTIONS_HELP}</HelpTip>
            </div>
            <div className="setting-row">
              <Switch checked={Boolean(showNumber)} onChange={onNumberChange}>
                Show question number
              </Switch>
              <HelpTip label="Show question number">{NUMBER_HELP}</HelpTip>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
