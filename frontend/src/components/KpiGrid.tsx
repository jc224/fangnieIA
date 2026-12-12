import type { Kpis, Period } from "../api/hooks/useDashboard";
import fr from "../i18n/fr.json";
import { formatGnf } from "../pages/Sales/labels";
import { EmptyState } from "./EmptyState";
import { Kpi } from "./Kpi";

const labels = fr.kpis;
const PERIODS: Period[] = [7, 30, 90];

type Props = {
  days: Period;
  onChange: (days: Period) => void;
  kpis?: Kpis;
  failed: boolean;
};

export function KpiGrid({ days, onChange, kpis, failed }: Props) {
  return (
    <div className="section">
      <div className="chips section" role="group" aria-label={labels.period}>
        {PERIODS.map((period) => (
          <button
            key={period}
            type="button"
            className={period === days ? "chip on" : "chip"}
            aria-pressed={period === days}
            onClick={() => onChange(period)}
          >
            {period} {labels.days}
          </button>
        ))}
      </div>
      {failed && <EmptyState message={labels.error} />}
      {kpis && (
        <div className="kpis">
          <Kpi
            label={labels.conversations}
            value={String(kpis.conversations)}
          />
          <Kpi label={labels.prospects} value={String(kpis.prospects)} />
          <Kpi
            label={labels.conversion}
            value={
              kpis.conversion_percent === null
                ? "-"
                : `${kpis.conversion_percent} %`
            }
          />
          <Kpi label={labels.revenue} value={formatGnf(kpis.revenue_gnf)} />
          <Kpi label={labels.appointments} />
          <Kpi label={labels.support} />
        </div>
      )}
    </div>
  );
}
