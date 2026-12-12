import type { ChatReply } from "../../api/hooks/useDashboard";
import fr from "../../i18n/fr.json";

const labels = fr.hub;

const AGENTS = [
  { key: "sales", available: true },
  { key: "social", available: true },
  { key: "tracking", available: true },
  { key: "appointments", available: false },
  { key: "specs", available: false },
  { key: "support", available: false },
  { key: "voice", available: false },
] as const;

/** The agent of the last request is highlighted. */
export function Hub({ active }: { active?: ChatReply["agent"] }) {
  return (
    <div className="hub">
      <div>
        <p className="mut">{labels.channels}</p>
        <div className="chan">
          {labels.channelList.map((channel) => (
            <span key={channel} className="pill">
              {channel}
            </span>
          ))}
        </div>
      </div>
      <div className="orch">
        <b>{fr.nav.home}</b>
        <small>{labels.rule}</small>
      </div>
      <div>
        <p className="mut">{labels.agents}</p>
        <div className="ags">
          {AGENTS.map(({ key, available }) => (
            <span
              key={key}
              className={
                !available ? "ag soon" : key === active ? "ag on" : "ag"
              }
              title={available ? undefined : fr.comingSoon}
            >
              {fr.nav[key]}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
