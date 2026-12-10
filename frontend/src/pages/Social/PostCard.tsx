import type { SocialPost } from "../../api/hooks/useContent";
import { Claims } from "../../components/Claims";
import { PostMedia } from "../../components/PostMedia";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";
import { PostActions } from "./PostActions";

// Conakry is UTC, whatever the time zone of the browser.
const DAY = new Intl.DateTimeFormat("fr-FR", {
  weekday: "short",
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});
const HOUR = new Intl.DateTimeFormat("fr-FR", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
});

export function PostCard({ post }: { post: SocialPost }) {
  const when = new Date(post.scheduled_at);
  return (
    <article className="item">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <b>
          {fr.social.platforms[post.platform]} · {DAY.format(when)}{" "}
          {fr.social.at} {HOUR.format(when)}
        </b>
        <Pill tone="gold">{fr.social.draftStatus[post.status]}</Pill>
      </div>
      <PostMedia url={post.media_url} video={post.platform === "tiktok"} />
      {post.message ? (
        <p className="message">{post.message}</p>
      ) : (
        <>
          <p>{post.text}</p>
          <p className="mut">
            {post.theme} · {post.call_to_action}
            <br />
            {post.hashtags.join(" ")}
          </p>
        </>
      )}
      <Claims warnings={post.warnings} />
      {post.text_soussou && (
        <details>
          <summary>{fr.social.soussou}</summary>
          <p>{post.text_soussou}</p>
        </details>
      )}
      {post.media_idea && (
        <details>
          <summary>{fr.social.mediaIdea}</summary>
          <p>{post.media_idea}</p>
        </details>
      )}
      <PostActions post={post} />
    </article>
  );
}
