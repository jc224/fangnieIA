import { useState } from "react";
import type { Approval, Decision } from "../../api/hooks/useApprovals";
import { Claims } from "../../components/Claims";
import { MusicConsent } from "../../components/MusicConsent";
import { PostMedia } from "../../components/PostMedia";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";
import { actionLabel, agentLabel } from "./labels";

type Props = {
  approval: Approval;
  highlighted: boolean;
  busy: boolean;
  onDecide: (decision: Decision) => void;
};

function TikTokChoices({
  options,
}: {
  options: NonNullable<Approval["tiktok_options"]>;
}) {
  if (options.mode === "manual") {
    return <p className="note">{fr.tiktok.manualHelp}</p>;
  }
  const yes = (allowed: boolean) => (allowed ? fr.tiktok.yes : fr.tiktok.no);
  return (
    <>
      <p className="mut">
        {fr.tiktok.privacy} :{" "}
        {options.privacy_level &&
          fr.tiktok.privacyLevels[options.privacy_level]}
        <br />
        {fr.tiktok.comment} : {yes(options.allow_comment)} · {fr.tiktok.duet} :{" "}
        {yes(options.allow_duet)} · {fr.tiktok.stitch} :{" "}
        {yes(options.allow_stitch)}
        <br />
        {options.your_brand && `${fr.tiktok.yourBrand}. `}
        {options.branded && `${fr.tiktok.branded}.`}
      </p>
      <MusicConsent branded={options.branded} />
    </>
  );
}

export function ApprovalCard({ approval, highlighted, busy, onDecide }: Props) {
  const [text, setText] = useState(approval.text);
  const { id } = approval;
  const changed = text.trim() !== approval.text;
  const empty = text.trim() === "";

  return (
    <article className={highlighted ? "item linked" : "item"}>
      <div className="row">
        <b>{actionLabel(approval.action_type)}</b>
        <Pill tone="gold">{agentLabel(approval.agent)}</Pill>
        <span className="mut">{approval.target_label}</span>
      </div>
      <PostMedia
        url={approval.media_url}
        video={approval.action_type === "publish_tiktok"}
      />
      {approval.context && (
        <p className="message">
          <span className="mut">{fr.approvals.received}</span>{" "}
          {approval.context}
        </p>
      )}
      {approval.quote_url && (
        <p>
          <a href={approval.quote_url} target="_blank" rel="noreferrer">
            {fr.approvals.quote}
          </a>
        </p>
      )}
      <Claims warnings={approval.warnings} />
      {!approval.editable && <p className="note">{fr.approvals.template}</p>}
      {approval.tiktok_options && (
        <TikTokChoices options={approval.tiktok_options} />
      )}
      <textarea
        aria-label={`${fr.approvals.draft} ${approval.target_label}`}
        rows={Math.min(12, Math.max(4, text.split("\n").length + 1))}
        maxLength={approval.tiktok_options ? 2200 : 4000}
        value={text}
        // Hiding sends no text, and a template is sent as it is.
        readOnly={approval.action_type === "hide_comment" || !approval.editable}
        onChange={(event) => setText(event.target.value)}
      />
      <div className="row">
        <button
          type="button"
          className="pri sm"
          disabled={busy || empty}
          onClick={() =>
            onDecide({
              id,
              action: "approve",
              text: changed ? text : undefined,
            })
          }
        >
          {fr.approvals.approve}
        </button>
        <button
          type="button"
          className="sm"
          disabled={busy || empty || !changed}
          onClick={() => onDecide({ id, action: "edit", text })}
        >
          {fr.approvals.edit}
        </button>
        <button
          type="button"
          className="sm dng"
          disabled={busy}
          onClick={() => onDecide({ id, action: "reject" })}
        >
          {fr.approvals.reject}
        </button>
      </div>
    </article>
  );
}
