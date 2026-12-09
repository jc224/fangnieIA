import type { ReactNode } from "react";
import { Navigate, Outlet } from "react-router-dom";
import { useMe } from "../api/hooks/useAuth";
import { EmptyState } from "../components/EmptyState";
import fr from "../i18n/fr.json";

export function RequireAuth() {
  const { data, isPending, isError } = useMe();
  if (isPending) return <EmptyState message={fr.health.loading} />;
  if (isError) return <EmptyState message={fr.health.error} />;
  if (!data) return <Navigate to="/connexion" replace />;
  return <Outlet />;
}

export function OwnerOnly({ children }: { children: ReactNode }) {
  return useMe().data?.role === "owner" ? (
    children
  ) : (
    <Navigate to="/" replace />
  );
}
