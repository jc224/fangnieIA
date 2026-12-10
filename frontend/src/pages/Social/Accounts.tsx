import { useSearchParams } from "react-router-dom";
import { useMe } from "../../api/hooks/useAuth";
import {
  useConnectAccount,
  useSocialAccounts,
  type Platform,
} from "../../api/hooks/useSocial";
import { EmptyState } from "../../components/EmptyState";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";

const PLATFORMS: Platform[] = ["facebook", "tiktok"];
const RESULTS: Record<string, string> = {
  ok: fr.social.connected,
  echec: fr.social.failed,
  prise: fr.social.taken,
};

export function ConnectionResult() {
  const [params] = useSearchParams();
  const result = params.get("connexion") ?? "";
  const message = RESULTS[result];
  if (!message) return null;
  return <p className={result === "ok" ? "note" : "error"}>{message}</p>;
}

export function Accounts() {
  const canConnect = useMe().data?.role === "owner";
  const accounts = useSocialAccounts();
  const connect = useConnectAccount();

  if (accounts.isError) return <EmptyState message={fr.social.error} />;
  if (!accounts.data) return <EmptyState message={fr.social.loading} />;

  return (
    <>
      {PLATFORMS.map((platform) => {
        const linked = accounts.data.filter((a) => a.platform === platform);
        return (
          <div className="item" key={platform}>
            <div className="row">
              <b>{fr.social.platforms[platform]}</b>
              {linked.length === 0 && <Pill>{fr.social.status.none}</Pill>}
            </div>
            {linked.map((account) => (
              <div className="row" key={account.id}>
                <span>{account.name}</span>
                <Pill tone={account.status === "expired" ? "red" : "grn"}>
                  {fr.social.status[account.status]}
                </Pill>
              </div>
            ))}
            {canConnect && (
              <div className="row">
                <button
                  type="button"
                  className="sm"
                  disabled={connect.isPending}
                  onClick={() => connect.mutate(platform)}
                >
                  {linked.length ? fr.social.reconnect : fr.social.connect}{" "}
                  {fr.social.platforms[platform]}
                </button>
              </div>
            )}
          </div>
        );
      })}
      {connect.isError && <p className="error">{fr.social.failed}</p>}
    </>
  );
}
