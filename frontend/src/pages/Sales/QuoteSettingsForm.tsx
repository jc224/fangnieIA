import type { FormEvent } from "react";
import {
  useQuoteSettings,
  useSaveQuoteSettings,
  type QuoteSettings,
} from "../../api/hooks/useSales";
import { EmptyState } from "../../components/EmptyState";
import fr from "../../i18n/fr.json";

const labels = fr.quoteSettings;

function Form({
  settings,
  canEdit,
}: {
  settings: QuoteSettings;
  canEdit: boolean;
}) {
  const save = useSaveQuoteSettings();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    save.mutate({
      issuer_name: String(data.get("issuer_name")),
      issuer_address: String(data.get("issuer_address")),
      validity_days: Number(data.get("validity_days")),
      deposit_percent: Number(data.get("deposit_percent")),
      color: String(data.get("color")),
    });
  }

  return (
    <form onSubmit={submit}>
      <fieldset disabled={!canEdit}>
        <label>
          {labels.issuerName}
          <input
            name="issuer_name"
            maxLength={120}
            defaultValue={settings.issuer_name}
          />
        </label>
        <label>
          {labels.issuerAddress}
          <input
            name="issuer_address"
            maxLength={200}
            defaultValue={settings.issuer_address}
          />
        </label>
        <label>
          {labels.validity}
          <input
            name="validity_days"
            type="number"
            required
            min={1}
            max={365}
            defaultValue={settings.validity_days}
          />
        </label>
        <label>
          {labels.deposit}
          <input
            name="deposit_percent"
            type="number"
            required
            min={0}
            max={100}
            defaultValue={settings.deposit_percent}
          />
        </label>
        <label>
          {labels.color}
          <input name="color" type="color" defaultValue={settings.color} />
        </label>
      </fieldset>
      {canEdit && (
        <button type="submit" className="pri" disabled={save.isPending}>
          {labels.save}
        </button>
      )}
      {save.isSuccess && <p className="note">{labels.saved}</p>}
      {save.isError && <p className="error">{save.error.message}</p>}
    </form>
  );
}

export function QuoteSettingsForm({ canEdit }: { canEdit: boolean }) {
  const settings = useQuoteSettings();

  if (settings.isError) return <EmptyState message={labels.error} />;
  if (!settings.data) return <EmptyState message={labels.loading} />;
  return <Form settings={settings.data} canEdit={canEdit} />;
}
