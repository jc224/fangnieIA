import type { ReactNode } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useMe } from "../api/hooks/useAuth";
import { EmptyState } from "../components/EmptyState";
import fr from "../i18n/fr.json";
import { canOpen, type NavEntry } from "./navigation";

export function RequireAuth() {
  const { data, isPending, isError } = useMe();
  const location = useLocation();
  if (isPending) return <EmptyState message={fr.health.loading} />;
  if (isError) return <EmptyState message={fr.health.error} />;
  if (!data) {
    // Kept so that a link received by WhatsApp survives the login.
    const from = `${location.pathname}${location.search}`;
    return <Navigate to="/connexion" replace state={{ from }} />;
  }
  return <Outlet />;
}

export function Allowed({
  entry,
  children,
}: {
  entry: NavEntry;
  children: ReactNode;
}) {
  return canOpen(entry, useMe().data) ? children : <Navigate to="/" replace />;
}
