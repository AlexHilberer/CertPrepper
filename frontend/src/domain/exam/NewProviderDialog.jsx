import { useState } from 'react';
import useAction from '../../shared/hooks/useAction.js';
import { api } from '../../shared/lib/api.js';
import FormDialog from '../../shared/ui/FormDialog.jsx';
import { Field } from '../../shared/ui/FormBits.jsx';

export default function NewProviderDialog({ onClose, onCreated }) {
  const [name, setName] = useState('');
  const [websiteUrl, setWebsiteUrl] = useState('');
  const [logo, setLogo] = useState(null);
  const save = useAction(async () => {
    const form = new FormData();
    form.append('name', name);
    form.append('website_url', websiteUrl);
    if (logo) form.append('logo', logo);
    onCreated(await api.createProvider(form));
  });
  const errors = save.fields;

  return (
    <FormDialog
      title="New provider"
      onClose={onClose}
      onSubmit={save.run}
      isBusy={save.isBusy}
      error={errors.form}
      submitLabel="Create provider"
      busyLabel="Creating…"
    >
      <Field label="Name" error={errors.name} isRequired>
        {control => (
          <input
            {...control}
            className="editor-input"
            value={name}
            onChange={event => setName(event.target.value)}
            placeholder="HashiCorp"
            autoFocus
          />
        )}
      </Field>
      <Field label="Website" error={errors.website_url}>
        {control => (
          <input
            {...control}
            className="editor-input"
            value={websiteUrl}
            onChange={event => setWebsiteUrl(event.target.value)}
            placeholder="https://www.hashicorp.com"
          />
        )}
      </Field>
      <Field label="Logo" hint="PNG, JPEG, GIF or WebP, up to 5 MB." error={errors.logo}>
        {control => (
          <input
            {...control}
            type="file"
            accept="image/png,image/jpeg,image/gif,image/webp"
            onChange={event => setLogo(event.target.files[0] ?? null)}
          />
        )}
      </Field>
    </FormDialog>
  );
}
