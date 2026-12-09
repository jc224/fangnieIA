import { NavLink, Outlet } from "react-router-dom";
import fr from "../i18n/fr.json";
import { AGENT_PAGES, STEERING_PAGES } from "./navigation";

function navLinks(entries: typeof AGENT_PAGES) {
  return entries.map(({ key, path }) => (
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
