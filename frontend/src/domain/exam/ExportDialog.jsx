import { useState } from 'react';
import { api } from '../../shared/lib/api.js';
import Dialog from '../../shared/ui/Dialog.jsx';
import Segmented from '../../shared/ui/Segmented.jsx';
import Switch from '../../shared/ui/Switch.jsx';
import useAction from '../../shared/hooks/useAction.js';
import { findVariant, isBuiltOnRequest, UNVERIFIED_MODES, unverifiedQuery } from './exportOptions.js';
import StateChip from './StateChip.jsx';
import useBuildPolling from './useBuildPolling.js';
import { formatDateTime } from '../../shared/lib/format.js';
import useFetch from '../../shared/hooks/useFetch.js';
import Icon from '../../shared/ui/Icon.jsx';
import { FieldError } from '../../shared/ui/FormBits.jsx';

const PLACEMENTS = [
  ['appendix', 'In appendix'],
  ['inline', 'With each question'],
];

function Placement({ title, value, onChange }) {
  return (
    <fieldset className="export-group">
      <legend>{title}</legend>
      <Segmented label={title} options={PLACEMENTS} value={value} onChange={onChange} />
    </fieldset>
  );
}

export default function ExportDialog({ exam, onClose }) {
  const [choice, setChoice] = useState({
    solutions: true,
    explanations: false,
    unverified: 'none',
    caseStudies: 'appendix',
    scenarios: 'inline',
  });
  const list = useFetch(
    () => api.exportList(exam.slug, { unverified: unverifiedQuery(choice.unverified) }),
    [exam.slug, choice.unverified],
  );
  const buildsOnRequest = isBuiltOnRequest(choice.unverified);
  const variants = list.data?.variants ?? [];
  const hasCaseStudies = variants.some(variant => variant.case_studies);
  const hasScenarios = variants.some(variant => variant.scenarios);
  const selected = findVariant(variants, choice);
  const update = patch => setChoice(current => ({ ...current, ...patch }));

  const build = useAction(
    { label: 'Requesting the PDF', success: 'PDF requested. It appears in this list when it is ready.' },
    async () => {
      await api.buildExport(exam.slug, selected.key);
      list.reload();
    },
  );
  const error = build.error ?? list.error;

  useBuildPolling(variants, list.reload);

  return (
    <Dialog title={`Download ${exam.code} as PDF`} onClose={onClose}>
      <div className="dialog-body">
        <div className="export-toggles">
          <Switch checked={choice.solutions} onChange={solutions => update({ solutions })}>
            Include solutions
          </Switch>
          <Switch
            checked={choice.explanations && choice.solutions}
            onChange={explanations => update({ explanations })}
            disabled={!choice.solutions}
          >
            …with explanations
          </Switch>
        </div>
        <fieldset className="export-group">
          <legend>Unverified questions</legend>
          <Segmented
            label="Unverified questions"
            options={UNVERIFIED_MODES}
            value={choice.unverified}
            onChange={unverified => update({ unverified })}
          />
        </fieldset>
        {buildsOnRequest && (
          <p className="note">
            {choice.unverified === 'own' ? 'PDFs with your own unverified questions' : 'PDFs with unverified questions'}{' '}
            are not built ahead of time. They are built when you ask, which can take a while (usually a few minutes),
            and are kept for the next time. You can close this window; the PDF will be here when it is ready.
          </p>
        )}
        {(hasCaseStudies || hasScenarios) && (
          <div className="export-choices">
            {hasCaseStudies && (
              <Placement
                title="Case studies"
                value={choice.caseStudies}
                onChange={caseStudies => update({ caseStudies })}
              />
            )}
            {hasScenarios && (
              <Placement title="Scenarios" value={choice.scenarios} onChange={scenarios => update({ scenarios })} />
            )}
          </div>
        )}
        <p className="hint">Pre-built for fast access.</p>
      </div>
      <footer className="dialog-footer">
        <span className="export-count" role="status">
          {error ? (
            <FieldError message={error.message} />
          ) : !list.data ? (
            'Checking the PDFs…'
          ) : !selected ? (
            'This combination is not offered.'
          ) : selected.state === 'building' ? (
            'Building this PDF… this can take a while. You can close this window.'
          ) : selected.url ? (
            <>
              {selected.state !== 'outdated' && (
                <>
                  <StateChip state={selected.state} />{' '}
                </>
              )}
              {formatDateTime(selected.generated_at)}
            </>
          ) : buildsOnRequest ? (
            'This PDF has not been built yet.'
          ) : (
            'This PDF has not been built yet. Ask an admin to build it.'
          )}
        </span>
        <button type="button" className="button button-text" onClick={onClose}>
          Close
        </button>
        {selected?.url && (
          <a className="button button-primary" href={selected.url}>
            <Icon name="download" />
            Download PDF
          </a>
        )}
        {selected && buildsOnRequest && selected.state !== 'building' && (
          <button
            type="button"
            className={`button ${selected.url ? 'button-text' : 'button-primary'}`}
            onClick={build.run}
            disabled={build.isBusy}
          >
            {selected.url ? 'Rebuild' : 'Build this PDF'}
          </button>
        )}
        {!selected?.url && !(selected && buildsOnRequest && selected.state !== 'building') && (
          <button type="button" className="button button-primary" disabled>
            {selected?.state === 'building' ? 'Building…' : 'Download PDF'}
          </button>
        )}
      </footer>
    </Dialog>
  );
}
