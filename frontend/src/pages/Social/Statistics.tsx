import {
  useStatistics,
  type PostStatistics,
} from "../../api/hooks/useStatistics";
import { DataTable, type Column } from "../../components/DataTable";
import { EmptyState } from "../../components/EmptyState";
import fr from "../../i18n/fr.json";

const labels = fr.statistics;

function excerpt(text: string) {
  return text.length > 60 ? `${text.slice(0, 60)}...` : text;
}

/** A dash when Facebook does not give the value: nothing is estimated. */
function figure(value: number | null) {
  return value === null ? "-" : value.toLocaleString("fr-FR");
}

const COLUMNS: Column<PostStatistics>[] = [
  { label: labels.publication, render: (post) => excerpt(post.text) },
  { label: labels.reach, numeric: true, render: (post) => figure(post.reach) },
  { label: labels.views, numeric: true, render: (post) => figure(post.views) },
  {
    label: labels.interactions,
    numeric: true,
    render: (post) => figure(post.interactions),
  },
  {
    label: labels.clicks,
    numeric: true,
    render: (post) => figure(post.clicks),
  },
  {
    label: labels.prospects,
    numeric: true,
    render: (post) => figure(post.prospects),
  },
];

function Ranking(props: {
  title: string;
  ids: string[];
  posts: PostStatistics[];
}) {
  if (props.ids.length === 0) return null;
  return (
    <>
      <h3>{props.title}</h3>
      <ol>
        {props.ids.map((id) => {
          const post = props.posts.find((one) => one.post_id === id);
          return post && <li key={id}>{excerpt(post.text)}</li>;
        })}
      </ol>
    </>
  );
}

export function Statistics() {
  const statistics = useStatistics();

  if (statistics.isError) return <EmptyState message={labels.error} />;
  if (!statistics.data) return <EmptyState message={labels.loading} />;
  const { posts, top, flop } = statistics.data;
  if (posts.length === 0) return <EmptyState message={labels.empty} />;
  return (
    <>
      <Ranking title={labels.top} ids={top} posts={posts} />
      <Ranking title={labels.flop} ids={flop} posts={posts} />
      <DataTable
        columns={COLUMNS}
        rows={posts}
        rowKey={(post) => post.post_id}
      />
    </>
  );
}
