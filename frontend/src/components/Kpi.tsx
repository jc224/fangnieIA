export function Kpi({
  label,
  value,
  trend,
}: {
  label: string;
  value: string;
  trend?: string;
}) {
  return (
    <div className="kpi">
      <span>{label}</span>
      <b>{value}</b>
      {trend && <em>{trend}</em>}
    </div>
  );
}
