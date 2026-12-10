import type { FormEvent } from "react";
import { useDraftPost, type DraftRequest } from "../../api/hooks/useContent";
import fr from "../../i18n/fr.json";

const THEMES: DraftRequest["theme"][] = [
  "Promotion",
  "Astuce",
  "Nouveauté",
  "Coulisses",
];
const TONES: DraftRequest["tone"][] = [
  "Chaleureux",
  "Professionnel",
  "Énergique",
];

function tomorrow() {
  return new Date(Date.now() + 86_400_000).toISOString().slice(0, 10);
}

export function NewPost() {
  const draft = useDraftPost();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const value = (name: string) => String(form.get(name));
    draft.mutate({
      platform: value("platform") as DraftRequest["platform"],
      theme: value("theme") as DraftRequest["theme"],
      tone: value("tone") as DraftRequest["tone"],
      // Conakry is UTC.
      scheduled_at: `${value("date")}T${value("time")}:00Z`,
      careful: form.get("careful") === "on",
    });
  }

  return (
    <form onSubmit={submit}>
      <div className="half" style={{ gap: 10 }}>
        <label>
          {fr.social.network}
          <select name="platform">
            <option value="facebook">{fr.social.platforms.facebook}</option>
            <option value="tiktok">{fr.social.platforms.tiktok}</option>
          </select>
        </label>
        <label>
          {fr.social.theme}
          <select name="theme">
            {THEMES.map((theme) => (
              <option key={theme}>{theme}</option>
            ))}
          </select>
        </label>
        <label>
          {fr.social.tone}
          <select name="tone">
            {TONES.map((tone) => (
              <option key={tone}>{tone}</option>
            ))}
          </select>
        </label>
        <label>
          {fr.social.date}
          <input type="date" name="date" defaultValue={tomorrow()} required />
        </label>
        <label>
          {fr.social.time}
          <input type="time" name="time" defaultValue="18:00" required />
        </label>
      </div>
      <label className="row check">
        <input type="checkbox" name="careful" />
        {fr.social.careful}
      </label>
      <button type="submit" className="pri" disabled={draft.isPending}>
        {draft.isPending ? fr.social.generating : fr.social.generate}
      </button>
      {draft.isSuccess && <p className="note">{fr.social.postReady}</p>}
      {draft.isError && <p className="error">{draft.error.message}</p>}
    </form>
  );
}
