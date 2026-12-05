import { newSeed } from '../question/shuffleOptions.js';
import { useAuth } from '../../shared/session/auth.jsx';
import { useNotify } from '../../shared/session/notify.jsx';
import HelpTip from '../../shared/ui/HelpTip.jsx';
import Icon from '../../shared/ui/Icon.jsx';
import Switch from '../../shared/ui/Switch.jsx';
import { NUMBER_HELP, OWN_UNVERIFIED_HELP } from './studyHelp.js';

const MIX_HELP =
  'Shuffle the answer options of each question where their order means nothing, so you learn the answer and not its position. The same mix comes back every time until you mix again.';

const CARDS_MIX_HELP =
  'Shuffle the answer options of each question where their order means nothing. A card gets a new order every time it comes up, so you learn the answer and not its position.';

/**
 * The order and answer-mixing choices of a study mode. A shuffle is saved as its seed (empty when off), so the
 * same order comes back on the next visit; `againLabel` adds a button that draws a new seed (not on index cards).
 */
const OPTIONS = {
  practice: [
    { key: 'own_unverified_practice', label: 'Include unverified by me', help: OWN_UNVERIFIED_HELP },
    {
      key: 'random_practice',
      label: 'Random order',
      help: 'Show the questions in a random order. The same order comes back every time until you shuffle again.',
      isSeed: true,
      againLabel: 'Shuffle again',
    },
    { key: 'mix_practice', label: 'Mix answer options', help: MIX_HELP, isSeed: true, againLabel: 'Mix again' },
    { key: 'show_number_practice', label: 'Show question number', help: NUMBER_HELP },
  ],
  cards: [
    { key: 'own_unverified_cards', label: 'Include unverified by me', help: OWN_UNVERIFIED_HELP },
    {
      key: 'random_cards',
      label: 'Random order, weak cards more often',
      help: 'The next card is drawn at random, and the ones you know less well come up more often. Off: the cards come in question order.',
    },
    { key: 'mix_cards', label: 'Mix answer options', help: CARDS_MIX_HELP, isSeed: true },
    { key: 'show_number_cards', label: 'Show question number', help: NUMBER_HELP },
  ],
  exam: [
    { key: 'own_unverified_exam', label: 'Include unverified by me', help: OWN_UNVERIFIED_HELP },
    { key: 'mix_exam', label: 'Mix answer options', help: MIX_HELP, isSeed: true, againLabel: 'Mix again' },
    { key: 'show_number_exam', label: 'Show question number', help: NUMBER_HELP },
  ],
};

export default function StudyOptions({ mode, showAgain = true }) {
  const { user, savePreferences } = useAuth();
  const banners = useNotify();
  const save = changes =>
    savePreferences(changes).catch(error =>
      banners.show({
        id: 'study-option-not-saved',
        tone: 'error',
        text: `The setting could not be saved: ${error.message}`,
      }),
    );
  return (
    <div className="study-options">
      {OPTIONS[mode].map(({ key, label, help, isSeed, againLabel }) => {
        const value = user.preferences[key];
        const change = checked => save({ [key]: isSeed ? (checked ? newSeed() : '') : checked });
        return (
          <div key={key} className="setting-row">
            <Switch checked={Boolean(value)} onChange={change}>
              {label}
            </Switch>
            <HelpTip label={label}>{help}</HelpTip>
            {showAgain && againLabel && value && (
              <button
                type="button"
                className="button button-text settings-again"
                onClick={() => save({ [key]: newSeed() })}
              >
                <Icon name="swap" />
                {againLabel}
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}
