import { NavLink, Outlet } from "react-router-dom";
import { useMe } from "../api/hooks/useAuth";
import fr from "../i18n/fr.json";
import { AGENT_PAGES, STEERING_PAGES } from "./navigation";

function navLinks(entries: typeof AGENT_PAGES, isOwner: boolean) {
  return entries
    .filter(({ ownerOnly }) => isOwner || !ownerOnly)
    .map(({ key, path }) => (
      <NavLink
        key={key}
        to={path}
        end
        className={({ isActive }) => (isActive ? "on" : "")}
      >
        <i />
        {fr.nav[key]}
      </NavLink>
    ));
}

export function Shell() {
  const isOwner = useMe().data?.role === "owner";

  return (
    <div className="app">
      <nav className="side" aria-label={fr.nav.label}>
        <div className="brand">
          <span className="logo">{fr.app.logo}</span>
          {fr.app.title}
        </div>
        {navLinks(AGENT_PAGES, isOwner)}
        <div className="sep">{fr.nav.steering}</div>
        {navLinks(STEERING_PAGES, isOwner)}
      </nav>
      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
