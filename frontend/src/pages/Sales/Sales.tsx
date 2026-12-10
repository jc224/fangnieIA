import { useLeads, type Lead } from "../../api/hooks/useLeads";
import { DataTable, type Column } from "../../components/DataTable";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";

const labels = fr.sales;
const date = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "Africa/Conakry",
});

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
  { label: labels.source, render: (lead) => labels.sources[lead.source] },
  {
    label: labels.message,
    render: (lead) =>
      lead.message ?? <span className="mut">{labels.erased}</span>,
  },
  {
    label: labels.lastActivity,
    render: (lead) => date.format(new Date(lead.last_activity_at)),
  },
];

function Prospects() {
  const leads = useLeads();

  if (leads.isError) return <EmptyState message={labels.error} />;
  if (!leads.data) return <EmptyState message={labels.loading} />;
  if (leads.data.length === 0) return <EmptyState message={labels.empty} />;
  return (
    <DataTable columns={COLUMNS} rows={leads.data} rowKey={(lead) => lead.id} />
  );
}

export function Sales() {
  return (
    <>
      <PageHeader {...fr.pages.sales} />
      <Panel title={labels.prospects}>
        <Prospects />
      </Panel>
    </>
  );
}
