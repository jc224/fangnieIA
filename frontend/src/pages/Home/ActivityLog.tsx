import { useActivity, type Activity } from "../../api/hooks/useDashboard";
import { EmptyState } from "../../components/EmptyState";
import { Panel } from "../../components/Panel";
import fr from "../../i18n/fr.json";

const labels = fr.activity;
const agents: Record<string, string> = fr.approvals.agents;
const actions: Record<string, string> = fr.approvals.actions;

const time = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Africa/Conakry",
});

function detail(entry: Activity) {
  return [
    entry.action_type && actions[entry.action_type],
    entry.target_label,
  ].filter(Boolean);
}

function Entries() {
  const activity = useActivity();

  if (activity.isError) return <EmptyState message={labels.error} />;
  if (!activity.data) return <EmptyState message={labels.loading} />;
  if (activity.data.length === 0) return <EmptyState message={labels.empty} />;
  return (
    <ul className="log">
      {activity.data.map((entry) => (
        <li key={entry.id}>
          <time dateTime={entry.created_at}>
            {time.format(new Date(entry.created_at))}
          </time>
          <span>
            {entry.agent && <b>{agents[entry.agent]} · </b>}
            {[labels.types[entry.type], ...detail(entry)].join(" · ")}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function ActivityLog() {
  return (
    <Panel title={labels.title}>
      <Entries />
    </Panel>
  );
}
