import { useCallback, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  useApprovals,
  useDecideApproval,
  useLinkedApproval,
  type Approval,
  type Decision,
} from "../../api/hooks/useApprovals";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import { Pill } from "../../components/Pill";
import { Toast } from "../../components/Toast";
import fr from "../../i18n/fr.json";
import { ApprovalCard } from "./ApprovalCard";
import { actionLabel } from "./labels";

const TONES = {
  pending: "gold",
  approved: "gold",
  executed: "grn",
  rejected: "red",
  failed: "red",
  expired: undefined,
} as const;

const DONE: Record<Decision["action"], string> = {
  approve: fr.approvals.approved,
  edit: fr.approvals.edited,
  reject: fr.approvals.rejected,
};

function LinkNotice() {
  const [params] = useSearchParams();
  const linked = useLinkedApproval(
    params.get("demande"),
    params.get("signature"),
  );

  if (linked.isError) {
    return <p className="error">{fr.approvals.invalidLink}</p>;
  }
  if (linked.data && linked.data.status !== "pending") {
    return <p className="note">{fr.approvals.alreadyHandled}</p>;
  }
  return null;
}

function History({ items }: { items: Approval[] }) {
  if (items.length === 0) {
    return <EmptyState message={fr.approvals.noHistory} />;
  }
  return items.map((item) => (
    <div className="item" key={item.id}>
      <div className="row">
        <b>{actionLabel(item.action_type)}</b>
        <Pill tone={TONES[item.status]}>
          {fr.approvals.status[item.status]}
        </Pill>
      </div>
      <span className="mut">{item.target_label}</span>
    </div>
  ));
}

export function Approvals() {
  const [params] = useSearchParams();
  const pending = useApprovals("pending");
  const history = useApprovals("history");
  const decide = useDecideApproval();
  const [toast, setToast] = useState("");
  const closeToast = useCallback(() => setToast(""), []);

  function onDecide(decision: Decision) {
    decide.mutate(decision, {
      onSuccess: () => setToast(DONE[decision.action]),
      onError: () => setToast(fr.approvals.error),
    });
  }

  function pendingList() {
    if (pending.isError) return <EmptyState message={fr.approvals.error} />;
    if (!pending.data) return <EmptyState message={fr.approvals.loading} />;
    if (pending.data.length === 0) {
      return <EmptyState message={fr.approvals.nothing} />;
    }
    return pending.data.map((approval) => (
      <ApprovalCard
        key={approval.id}
        approval={approval}
        highlighted={approval.id === params.get("demande")}
        busy={decide.isPending}
        onDecide={onDecide}
      />
    ));
  }

  return (
    <>
      <PageHeader {...fr.pages.approvals} />
      <LinkNotice />
      <div className="two">
        <Panel title={`${fr.approvals.pending} (${pending.data?.length ?? 0})`}>
          {pendingList()}
        </Panel>
        <Panel title={fr.approvals.history}>
          <History items={history.data ?? []} />
        </Panel>
      </div>
      {toast && <Toast message={toast} onClose={closeToast} />}
    </>
  );
}
