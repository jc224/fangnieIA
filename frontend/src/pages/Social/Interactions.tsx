import { Link } from "react-router-dom";
import { useInteractions, type Interaction } from "../../api/hooks/useContent";
import { Claims } from "../../components/Claims";
import { EmptyState } from "../../components/EmptyState";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";

const labels = fr.interactions;

function label(values: Record<string, string>, key: string) {
  return values[key] ?? key;
}

function InteractionCard({ item }: { item: Interaction }) {
  const urgent = item.urgency !== "normal";
  const alert = urgent || item.intent === "reclamation";
  return (
    <article className="item">
      <div className="row">
        <b>{item.author_name ?? labels.visitor}</b>
        <Pill>{labels.kinds[item.kind]}</Pill>
        {item.intent && (
          <Pill tone={alert ? "red" : "gold"}>
            {label(labels.intents, item.intent)}
            {urgent && ` · ${labels.urgent}`}
          </Pill>
        )}
        <Pill tone={item.status === "replied" ? "grn" : undefined}>
          {labels.status[item.status]}
        </Pill>
      </div>
      <p>« {item.text} »</p>
      {item.status === "escalated" && item.escalation_reason && (
        <p className={alert ? "error" : "mut"}>
          {labels.takeOver} {label(labels.reasons, item.escalation_reason)}
        </p>
      )}
      {item.reply_draft && (
        <p className="mut">
          {labels.reply} {item.reply_draft}
        </p>
      )}
      <Claims warnings={item.warnings} />
    </article>
  );
}

export function Interactions() {
  const interactions = useInteractions();

  if (interactions.isError) return <EmptyState message={labels.error} />;
  if (!interactions.data) return <EmptyState message={labels.loading} />;
  if (interactions.data.length === 0) {
    return <EmptyState message={labels.empty} />;
  }
  return (
    <>
      <Link to="/validations">{fr.social.toValidate}</Link>
      {interactions.data.map((item) => (
        <InteractionCard key={item.id} item={item} />
      ))}
    </>
  );
}
