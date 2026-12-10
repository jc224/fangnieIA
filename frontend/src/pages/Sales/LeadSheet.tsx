import type { Lead } from "../../api/hooks/useLeads";
import { Panel } from "../../components/Panel";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";
import { formatDate, formatGnf } from "./labels";
import { LeadQuotes } from "./LeadQuotes";
import { ScoreBar } from "./ScoreBar";

const labels = fr.sales;
// A factor worth this much fills its bar, as in the simulation.
const FULL_FACTOR = 3.2;
const TONES = { hot: "red", warm: "gold", cold: undefined } as const;

function answers(lead: Lead): [string, string | null][] {
  return [
    [labels.need, lead.need],
    [
      labels.budget,
      lead.budget_gnf === null ? null : formatGnf(lead.budget_gnf),
    ],
    [labels.timeline, lead.timeline && labels.timelines[lead.timeline]],
    [
      labels.decisionMaker,
      lead.decision_maker === null
        ? null
        : labels[lead.decision_maker ? "yes" : "no"],
    ],
  ];
}

export function LeadSheet({ lead }: { lead: Lead }) {
  return (
    <Panel title={lead.name ?? fr.interactions.visitor}>
      <p className="mut">
        {labels.sources[lead.source]} · {labels.lastActivity} :{" "}
        {formatDate(lead.last_activity_at)}
      </p>
      <p className="row">
        <b>
          {labels.score} {lead.score} / 100
        </b>
        <Pill tone={TONES[lead.temperature]}>
          {labels.temperatures[lead.temperature]}
        </Pill>
      </p>
      <h3>{labels.why}</h3>
      {lead.factors.map((factor) => (
        <div key={factor.key} className="row factor">
          <span>{labels.factors[factor.key]}</span>
          <ScoreBar percent={(factor.points / FULL_FACTOR) * 100} tone="ok" />
          <span className="num mut">
            +{factor.points.toLocaleString("fr-FR")}
          </span>
        </div>
      ))}
      <h3>{labels.sheet}</h3>
      <dl>
        {answers(lead).map(([label, value]) => (
          <div key={label}>
            <dt className="mut">{label}</dt>
            <dd>{value ?? <span className="mut">{labels.unknown}</span>}</dd>
          </div>
        ))}
        <div>
          <dt className="mut">{labels.message}</dt>
          <dd>
            {lead.message ?? <span className="mut">{labels.erased}</span>}
          </dd>
        </div>
      </dl>
      <LeadQuotes key={lead.id} leadId={lead.id} />
      <h3>{labels.followUps}</h3>
      {lead.follow_ups.length === 0 && (
        <p className="mut">{labels.noFollowUp}</p>
      )}
      <ul>
        {lead.follow_ups.map((followUp) => (
          <li key={followUp.step}>
            J+{followUp.step.slice(1)} · {formatDate(followUp.due_at)} :{" "}
            {labels.followUpStatus[followUp.status]}
          </li>
        ))}
      </ul>
    </Panel>
  );
}
