import { useLeads, useMoveLead, type Lead } from "../../api/hooks/useLeads";
import { EmptyState } from "../../components/EmptyState";
import { Panel } from "../../components/Panel";
import fr from "../../i18n/fr.json";
import { formatGnf } from "../Sales/labels";

const labels = fr.pipeline;
const STAGES = Object.keys(fr.sales.stages) as Lead["stage"][];

function Card({ lead }: { lead: Lead }) {
  const move = useMoveLead();
  const closed = lead.stage === "won" || lead.stage === "lost";
  const button = (action: "next" | "lose" | "reopen") => (
    <button
      type="button"
      className="sm"
      disabled={move.isPending}
      onClick={() => move.mutate({ id: lead.id, action })}
    >
      {labels[action]}
    </button>
  );

  return (
    <article className="item">
      <b>{lead.name ?? fr.interactions.visitor}</b>
      <p className="mut">
        {fr.sales.sources[lead.source]} · {labels.score} {lead.score}
        {lead.budget_gnf !== null && <> · {formatGnf(lead.budget_gnf)}</>}
      </p>
      <div className="row">
        {closed ? (
          button("reopen")
        ) : (
          <>
            {button("next")}
            {button("lose")}
          </>
        )}
      </div>
      {move.isError && <p className="error">{move.error.message}</p>}
    </article>
  );
}

function Columns() {
  const leads = useLeads();

  if (leads.isError) return <EmptyState message={fr.sales.error} />;
  if (!leads.data) return <EmptyState message={fr.sales.loading} />;
  if (leads.data.length === 0) return <EmptyState message={fr.sales.empty} />;
  return (
    <div className="kanban">
      {STAGES.map((stage) => {
        const found = leads.data.filter((lead) => lead.stage === stage);
        return (
          <section key={stage} aria-label={fr.sales.stages[stage]}>
            <h3>
              {fr.sales.stages[stage]} ({found.length})
            </h3>
            {found.map((lead) => (
              <Card key={lead.id} lead={lead} />
            ))}
          </section>
        );
      })}
    </div>
  );
}

export function Pipeline() {
  return (
    <div className="section">
      <Panel title={labels.title}>
        <Columns />
      </Panel>
    </div>
  );
}
