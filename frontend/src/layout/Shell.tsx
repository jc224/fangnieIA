import { NavLink, Outlet } from "react-router-dom";
import { useApprovals } from "../api/hooks/useApprovals";
import { useMe } from "../api/hooks/useAuth";
import { Badge } from "../components/Badge";
import fr from "../i18n/fr.json";
import {
  AGENT_PAGES,
  STEERING_PAGES,
  canOpen,
  type NavEntry,
} from "./navigation";

export function Shell() {
  const { data: me } = useMe();
  const pendingCount = useApprovals("pending").data?.length ?? 0;

  function navLinks(entries: NavEntry[]) {
    return entries
      .filter((entry) => canOpen(entry, me))
      .map(({ key, path }) => (
        <NavLink
          key={key}
          to={path}
          end
          className={({ isActive }) => (isActive ? "on" : "")}
        >
          <i />
          {fr.nav[key]}
          {key === "approvals" && <Badge count={pendingCount} />}
        </NavLink>
      ));
  }

  return (
    <div className="app">
      <nav className="side" aria-label={fr.nav.label}>
        <div className="brand">
          <span className="logo">{fr.app.logo}</span>
          {fr.app.title}
        </div>
        {navLinks(AGENT_PAGES)}
        <div className="sep">{fr.nav.steering}</div>
        {navLinks(STEERING_PAGES)}
      </nav>
      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
