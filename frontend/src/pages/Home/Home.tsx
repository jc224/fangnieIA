import { useState } from "react";
import { useMe } from "../../api/hooks/useAuth";
import {
  useKpis,
  type ChatReply,
  type Period,
} from "../../api/hooks/useDashboard";
import { useHealth } from "../../api/hooks/useHealth";
import { KpiGrid } from "../../components/KpiGrid";
import { PageHeader } from "../../components/PageHeader";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";
import { ActivityLog } from "./ActivityLog";
import { Chat } from "./Chat";
import { Hub } from "./Hub";

function OwnerKpis() {
  const [days, setDays] = useState<Period>(30);
  const kpis = useKpis(days);
  return (
    <KpiGrid
      days={days}
      onChange={setDays}
      kpis={kpis.data}
      failed={kpis.isError}
    />
  );
}

export function Home() {
  const { isPending, isError } = useHealth();
  const owner = useMe().data?.role === "owner";
  const [agent, setAgent] = useState<ChatReply["agent"]>();
  const state = isPending ? "loading" : isError ? "error" : "ok";
  const tone = { loading: undefined, error: "red", ok: "grn" } as const;

  return (
    <>
      <PageHeader {...fr.pages.home}>
        <Pill tone={tone[state]}>{fr.health[state]}</Pill>
      </PageHeader>
      <Hub active={agent} />
      {owner && <OwnerKpis />}
      <div className="two">
        <Chat onAgent={setAgent} />
        <ActivityLog />
      </div>
    </>
  );
}
