import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMe } from "../../api/hooks/useAuth";
import {
  useBusinessProfile,
  useSaveProfile,
  type BusinessProfile,
} from "../../api/hooks/useContent";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import fr from "../../i18n/fr.json";

const FIELDS = [
  { name: "activity", maxLength: 1000 },
  { name: "tone", maxLength: 200 },
  { name: "objectives", maxLength: 1000 },
  { name: "offer", maxLength: 1000 },
  { name: "hours", maxLength: 200 },
  { name: "forbidden_topics", maxLength: 1000 },
] as const;

function ProfileForm({ profile }: { profile: BusinessProfile }) {
  const canEdit = useMe().data?.role === "owner";
  const save = useSaveProfile();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const entries = FIELDS.map(({ name }) => [name, String(form.get(name))]);
    save.mutate(Object.fromEntries(entries) as BusinessProfile);
  }

  return (
    <form onSubmit={submit}>
      {FIELDS.map(({ name, maxLength }) => (
        <label key={name}>
          {fr.socialSettings[name]}
          <textarea
            name={name}
            rows={maxLength > 200 ? 3 : 1}
            maxLength={maxLength}
            defaultValue={profile[name]}
            readOnly={!canEdit}
          />
        </label>
      ))}
      {canEdit ? (
        <button type="submit" className="pri" disabled={save.isPending}>
          {fr.socialSettings.save}
        </button>
      ) : (
        <p className="note">{fr.socialSettings.ownerOnly}</p>
      )}
      {save.isSuccess && <p className="note">{fr.socialSettings.saved}</p>}
      {save.isError && <p className="error">{save.error.message}</p>}
    </form>
  );
}

export function Settings() {
  const profile = useBusinessProfile();

  return (
    <>
      <PageHeader {...fr.socialSettings.page}>
        <Link to="/reseaux">{fr.social.back}</Link>
      </PageHeader>
      <Panel>
        {profile.data ? (
          <ProfileForm profile={profile.data} />
        ) : (
          <EmptyState
            message={
              profile.isError
                ? fr.socialSettings.error
                : fr.socialSettings.loading
            }
          />
        )}
      </Panel>
    </>
  );
}
