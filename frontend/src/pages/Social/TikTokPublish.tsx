import { useState, type FormEvent } from "react";
import type { SocialPost } from "../../api/hooks/useContent";
import {
  useCreator,
  useSubmitTikTok,
  useTikTokSettings,
  type TikTokSubmission,
} from "../../api/hooks/useTikTok";
import { MusicConsent } from "../../components/MusicConsent";
import fr from "../../i18n/fr.json";
import { NO_CHOICE, TikTokChoices, type Choices } from "./TikTokChoices";

type Mode = TikTokSubmission["mode"];
const MODES: Mode[] = ["direct", "manual"];

function ModeChoice(props: { mode: Mode; onChange: (mode: Mode) => void }) {
  return (
    <fieldset>
      <legend className="mut">{fr.tiktok.mode}</legend>
      {MODES.map((mode) => (
        <label className="row check" key={mode}>
          <input
            type="radio"
            name="mode"
            checked={props.mode === mode}
            onChange={() => props.onChange(mode)}
          />
          {fr.tiktok[mode]}
        </label>
      ))}
    </fieldset>
  );
}

export function TikTokPublish({ post }: { post: SocialPost }) {
  const [mode, setMode] = useState<Mode>("direct");
  const [choices, setChoices] = useState<Choices>(NO_CHOICE);
  const [caption, setCaption] = useState(() =>
    [post.text, post.call_to_action, post.hashtags.join(" ")]
      .filter(Boolean)
      .join("\n\n"),
  );
  const settings = useTikTokSettings();
  const creator = useCreator(mode === "direct");
  const submit = useSubmitTikTok();
  const direct = mode === "direct";
  const noBrand = choices.disclose && !choices.your_brand && !choices.branded;
  const ready = !direct || (!!creator.data && !noBrand);

  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const when = String(new FormData(event.currentTarget).get("when"));
    submit.mutate({
      id: post.id,
      body: {
        ...(direct ? choices : NO_CHOICE),
        mode,
        caption,
        consent: true,
        // Conakry is UTC.
        scheduled_at: when ? `${when}:00Z` : null,
      },
    });
  }

  return (
    <form onSubmit={send}>
      <label>
        {fr.tiktok.caption}
        <textarea
          required
          maxLength={2200}
          rows={6}
          value={caption}
          onChange={(event) => setCaption(event.target.value)}
        />
      </label>
      <ModeChoice mode={mode} onChange={setMode} />
      {!direct && <p className="note">{fr.tiktok.manualHelp}</p>}
      {direct && creator.isError && (
        <p className="error">{creator.error.message}</p>
      )}
      {direct && creator.data && settings.data && (
        <TikTokChoices
          creator={creator.data}
          audited={settings.data.audited}
          choices={choices}
          onChange={setChoices}
        />
      )}
      <label>
        {fr.tiktok.schedule}
        <input type="datetime-local" name="when" />
      </label>
      {direct && (
        <>
          <MusicConsent branded={choices.branded} />
          <p className="mut">{fr.tiktok.processing}</p>
        </>
      )}
      <button
        type="submit"
        className="pri"
        disabled={!ready || submit.isPending}
        title={noBrand ? fr.tiktok.chooseBrand : undefined}
      >
        {fr.tiktok.submit}
      </button>
      {submit.isError && <p className="error">{submit.error.message}</p>}
    </form>
  );
}
