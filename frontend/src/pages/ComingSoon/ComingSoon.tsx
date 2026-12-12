import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import fr from "../../i18n/fr.json";
import type { PageKey } from "../../layout/navigation";

export function ComingSoon({ page }: { page: PageKey }) {
  return (
    <>
      <PageHeader {...fr.pages[page]} />
      <Panel>
        <EmptyState message={fr.comingSoon} />
      </Panel>
    </>
  );
}
