import { useState } from "react";
import { useKpis, type Kpis, type Period } from "../../api/hooks/useDashboard";
import { EmptyState } from "../../components/EmptyState";
import { KpiGrid } from "../../components/KpiGrid";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import fr from "../../i18n/fr.json";
import { ScoreBar } from "../Sales/ScoreBar";
import { Pipeline } from "./Pipeline";
import { Tasks } from "./Tasks";

const intentNames: Record<string, string> = fr.interactions.intents;

function Intents({ intents }: { intents: Kpis["intents"] }) {
  return (
    <Panel title={fr.intents.title}>
      {intents.length === 0 && <EmptyState message={fr.intents.empty} />}
      {intents.map(({ intent, percent }) => (
        <div key={intent} className="row factor">
          <span>{intentNames[intent]}</span>
          <ScoreBar
            percent={percent}
            tone={intent === "reclamation" ? "hot" : undefined}
          />
          <b className="num">{percent} %</b>
        </div>
      ))}
    </Panel>
  );
}

export function Tracking() {
  const [days, setDays] = useState<Period>(30);
  const kpis = useKpis(days);

  return (
    <>
      <PageHeader {...fr.pages.tracking} />
      <KpiGrid
        days={days}
        onChange={setDays}
        kpis={kpis.data}
        failed={kpis.isError}
      />
      <Pipeline />
      <div className="half">
        <Tasks />
        {kpis.data && <Intents intents={kpis.data.intents} />}
      </div>
    </>
  );
}
