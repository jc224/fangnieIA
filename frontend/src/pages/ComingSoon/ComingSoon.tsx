import type { ReactNode } from "react";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import fr from "../../i18n/fr.json";
import type { PageKey } from "../../layout/navigation";

export function ComingSoon({
  page,
  status,
}: {
  page: PageKey;
  status?: ReactNode;
}) {
  return (
    <>
      <PageHeader {...fr.pages[page]}>{status}</PageHeader>
      <Panel>
        <EmptyState message={fr.comingSoon} />
      </Panel>
    </>
  );
}
