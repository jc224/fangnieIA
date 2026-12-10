import {
  useCosts,
  type CostLine,
  type TenantCost,
} from "../../api/hooks/useCosts";
import { DataTable, type Column } from "../../components/DataTable";
import { EmptyState } from "../../components/EmptyState";
import { Kpi } from "../../components/Kpi";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";

const NUMBER = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 4 });
const usd = (value: number) => `${NUMBER.format(value)} $`;

function Lines({ title, lines }: { title: string; lines: CostLine[] }) {
  const columns: Column<CostLine>[] = [
    { label: title, render: (line) => line.label },
    {
      label: fr.costs.today,
      numeric: true,
      render: (line) => usd(line.today_usd),
    },
    {
      label: fr.costs.month,
      numeric: true,
      render: (line) => usd(line.month_usd),
    },
  ];
  return (
    <DataTable columns={columns} rows={lines} rowKey={(line) => line.label} />
  );
}

function TenantPanel({ tenant }: { tenant: TenantCost }) {
  return (
    <Panel title={tenant.name}>
      {tenant.alert && <Pill tone="red">{fr.costs.alert}</Pill>}
      <div className="kpis">
        <Kpi label={fr.costs.today} value={usd(tenant.today_usd)} />
        <Kpi label={fr.costs.month} value={usd(tenant.month_usd)} />
        <Kpi label={fr.costs.budget} value={usd(tenant.budget_usd)} />
      </div>
      {tenant.by_agent.length > 0 && (
        <div className="half">
          <Lines title={fr.costs.agent} lines={tenant.by_agent} />
          <Lines title={fr.costs.model} lines={tenant.by_model} />
        </div>
      )}
    </Panel>
  );
}

export function Costs() {
  const costs = useCosts();

  return (
    <>
      <PageHeader {...fr.pages.admin} />
      {costs.isError && <EmptyState message={fr.costs.error} />}
      <div className="grid">
        {costs.data?.map((tenant) => (
          <TenantPanel key={tenant.tenant_id} tenant={tenant} />
        ))}
      </div>
    </>
  );
}
