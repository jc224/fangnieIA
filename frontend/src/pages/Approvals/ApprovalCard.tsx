import { useState } from "react";
import type { Approval, Decision } from "../../api/hooks/useApprovals";
import { Claims } from "../../components/Claims";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";
import { actionLabel, agentLabel } from "./labels";

type Props = {
  approval: Approval;
  highlighted: boolean;
  busy: boolean;
  onDecide: (decision: Decision) => void;
};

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
      {approval.media_url && (
        <img src={approval.media_url} alt={fr.social.photoAlt} />
      )}
      {approval.context && (
        <p className="message">
          <span className="mut">{fr.approvals.received}</span>{" "}
          {approval.context}
        </p>
      )}
      <Claims warnings={approval.warnings} />
      <textarea
        aria-label={`${fr.approvals.draft} ${approval.target_label}`}
        rows={Math.min(12, Math.max(4, text.split("\n").length + 1))}
        maxLength={4000}
        value={text}
        // Hiding sends no text: there is nothing to change.
        readOnly={approval.action_type === "hide_comment"}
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
