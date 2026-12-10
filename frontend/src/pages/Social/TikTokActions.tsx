import { Link, useLocation } from "react-router-dom";
import type { SocialPost } from "../../api/hooks/useContent";
import { useConfirmShare, useVideoFile } from "../../api/hooks/useTikTok";
import fr from "../../i18n/fr.json";

/** One tap from the validated video to the TikTok application of the phone. */
function ManualShare({ post, url }: { post: SocialPost; url: string }) {
  const file = useVideoFile(url);
  const confirm = useConfirmShare();
  const files = file.data ? [file.data] : [];
  const shareable = files.length > 0 && !!navigator.canShare?.({ files });

  function share() {
    // Not awaited: sharing must start within the tap.
    void navigator.clipboard?.writeText(post.message ?? "");
    // A closed share sheet rejects; there is nothing to report.
    navigator.share({ files }).catch(() => undefined);
  }

  return (
    <>
      <p className="mut">{fr.tiktok.shareHelp}</p>
      <div className="row">
        {shareable ? (
          <button type="button" className="pri sm" onClick={share}>
            {fr.tiktok.share}
          </button>
        ) : (
          <a href={url} download>
            {fr.tiktok.download}
          </a>
        )}
        <button
          type="button"
          className="sm"
          disabled={confirm.isPending}
          onClick={() => confirm.mutate(post.id)}
        >
          {fr.tiktok.shared}
        </button>
      </div>
      {confirm.isError && <p className="error">{confirm.error.message}</p>}
    </>
  );
}

export function TikTokActions({ post }: { post: SocialPost }) {
  const { pathname } = useLocation();

  if (post.status === "pending_approval") {
    return <Link to="/validations">{fr.social.toValidate}</Link>;
  }
  if (post.status === "published") return null;
  if (post.status === "scheduled") {
    return post.tiktok_mode === "manual" && post.media_url ? (
      <ManualShare post={post} url={post.media_url} />
    ) : (
      <p className="mut">{fr.tiktok.processing}</p>
    );
  }
  return (
    <>
      {post.status === "failed" && (
        <p className="error">{fr.social.checkPage}</p>
      )}
      {pathname !== "/reseaux/video" && (
        <Link to={`/reseaux/video?post=${post.id}`}>{fr.tiktok.prepare}</Link>
      )}
    </>
  );
}
