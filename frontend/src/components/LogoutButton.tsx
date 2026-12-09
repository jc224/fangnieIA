import { useLogout } from "../api/hooks/useAuth";
import fr from "../i18n/fr.json";

export function LogoutButton() {
  const logout = useLogout();
  return (
    <button
      type="button"
      className="sm"
      disabled={logout.isPending}
      onClick={() => logout.mutate()}
    >
      {fr.login.logout}
    </button>
  );
}
