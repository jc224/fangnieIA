import { usePosts } from "../../api/hooks/useContent";
import { EmptyState } from "../../components/EmptyState";
import fr from "../../i18n/fr.json";
import { PostCard } from "./PostCard";

export function Calendar() {
  const posts = usePosts();

  if (posts.isError) return <EmptyState message={fr.social.calendarError} />;
  if (!posts.data) return <EmptyState message={fr.social.calendarLoading} />;
  if (posts.data.length === 0) {
    return <EmptyState message={fr.social.calendarEmpty} />;
  }
  return posts.data.map((post) => <PostCard key={post.id} post={post} />);
}
