import { useHealth } from "../../api/hooks/useHealth";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";
import { ComingSoon } from "../ComingSoon/ComingSoon";

export function Home() {
  const { isPending, isError } = useHealth();
  const state = isPending ? "loading" : isError ? "error" : "ok";
  const tone = { loading: undefined, error: "red", ok: "grn" } as const;

  return (
    <ComingSoon
      page="home"
      status={<Pill tone={tone[state]}>{fr.health[state]}</Pill>}
    />
  );
}
