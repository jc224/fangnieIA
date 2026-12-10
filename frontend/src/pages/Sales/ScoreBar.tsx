export function ScoreBar({
  percent,
  tone,
}: {
  percent: number;
  tone?: "hot" | "ok";
}) {
  return (
    <div
      className={tone ? `bar ${tone}` : "bar"}
      style={{ flex: 1 }}
      aria-hidden="true"
    >
      <i style={{ width: `${Math.min(100, percent)}%` }} />
    </div>
  );
}
