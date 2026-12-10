import { Link } from "react-router-dom";
import { useGenerateWeek } from "../../api/hooks/useContent";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import fr from "../../i18n/fr.json";
import { Accounts, ConnectionResult } from "./Accounts";
import { Calendar } from "./Calendar";
import { Interactions } from "./Interactions";
import { NewPost } from "./NewPost";
import { Statistics } from "./Statistics";

export function Social() {
  const week = useGenerateWeek();

  return (
    <>
      <PageHeader {...fr.pages.social}>
        <Link to="/reseaux/reglages">{fr.social.settings}</Link>
        <Link to="/reseaux/video">{fr.social.importVideo}</Link>
        <button
          type="button"
          className="pri"
          disabled={week.isPending}
          onClick={() => week.mutate()}
        >
          {week.isPending ? fr.social.generating : fr.social.generateWeek}
        </button>
      </PageHeader>
      <ConnectionResult />
      {week.isSuccess && <p className="note">{fr.social.weekReady}</p>}
      {week.isError && <p className="error">{week.error.message}</p>}
      <div className="half">
        <Panel title={fr.social.newPost}>
          <NewPost />
        </Panel>
        <Panel title={fr.social.calendar}>
          <Calendar />
        </Panel>
        <Panel title={fr.social.comments}>
          <Interactions />
        </Panel>
        <Panel title={fr.social.statistics}>
          <Statistics />
        </Panel>
        <Panel title={fr.social.accounts}>
          <Accounts />
        </Panel>
      </div>
    </>
  );
}
