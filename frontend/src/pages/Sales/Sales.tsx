import { useState } from "react";
import { Link } from "react-router-dom";
import { useLeads, type Lead } from "../../api/hooks/useLeads";
import { DataTable, type Column } from "../../components/DataTable";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";
import { formatDate } from "./labels";
import { LeadSheet } from "./LeadSheet";
import { ScoreBar } from "./ScoreBar";

const labels = fr.sales;

const COLUMNS: Column<Lead>[] = [
  {
    label: labels.name,
    render: (lead) => <b>{lead.name ?? fr.interactions.visitor}</b>,
  },
  {
    label: labels.stage,
    render: (lead) => (
      <Pill tone={lead.stage === "won" ? "grn" : undefined}>
        {labels.stages[lead.stage]}
      </Pill>
    ),
  },
  {
    label: labels.score,
    render: (lead) => (
      <div className="row score">
        <ScoreBar
          percent={lead.score}
          tone={lead.temperature === "hot" ? "hot" : undefined}
        />
        <b className="num">{lead.score}</b>
      </div>
    ),
  },
  {
    label: labels.lastActivity,
    render: (lead) => formatDate(lead.last_activity_at),
  },
];

function Prospects() {
  const leads = useLeads();
  const [selectedId, setSelectedId] = useState<string>();

  if (leads.isError) return <EmptyState message={labels.error} />;
  if (!leads.data) return <EmptyState message={labels.loading} />;
  if (leads.data.length === 0) return <EmptyState message={labels.empty} />;
  const selected =
    leads.data.find((lead) => lead.id === selectedId) ?? leads.data[0];
  return (
    <div className="two">
      <Panel title={`${labels.prospects} (${leads.data.length})`}>
        <DataTable
          columns={COLUMNS}
          rows={leads.data}
          rowKey={(lead) => lead.id}
          selectedKey={selected.id}
          onSelect={(lead) => setSelectedId(lead.id)}
        />
      </Panel>
      <LeadSheet lead={selected} />
    </div>
  );
}

export function Sales() {
  return (
    <>
      <PageHeader {...fr.pages.sales}>
        <Link to="/vente/catalogue">{labels.catalog}</Link>
      </PageHeader>
      <Prospects />
    </>
  );
}
