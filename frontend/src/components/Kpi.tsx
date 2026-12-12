import fr from "../i18n/fr.json";

/** Without a value, the figure is announced as not yet available. */
export function Kpi({
  label,
  value,
  trend,
}: {
  label: string;
  value?: string;
  trend?: string;
}) {
  return (
    <div className="kpi">
      <span>{label}</span>
      {value === undefined ? (
        <p className="mut">{fr.comingSoon}</p>
      ) : (
        <b>{value}</b>
      )}
      {trend && <em>{trend}</em>}
    </div>
  );
}
