import { useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { usePosts, type SocialPost } from "../../api/hooks/useContent";
import {
  useImportVideo,
  useProposeCaption,
  useTikTokSettings,
} from "../../api/hooks/useTikTok";
import { Claims } from "../../components/Claims";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import { Pill } from "../../components/Pill";
import { PostMedia } from "../../components/PostMedia";
import fr from "../../i18n/fr.json";
import { TikTokActions } from "./TikTokActions";
import { TikTokPublish } from "./TikTokPublish";

const EDITABLE: SocialPost["status"][] = ["draft", "rejected", "failed"];

function VideoImport({ post }: { post?: SocialPost }) {
  const [, setParams] = useSearchParams();
  const [tooLarge, setTooLarge] = useState(false);
  const settings = useTikTokSettings();
  const upload = useImportVideo();
  const maxMb = settings.data?.video_max_mb;

  function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    // Checked again by the server; this only spares a useless upload.
    const refused = maxMb !== undefined && file.size > maxMb * 1024 * 1024;
    setTooLarge(refused);
    if (refused) return;
    upload.mutate(
      { file, postId: post?.id },
      { onSuccess: ({ id }) => setParams({ post: id }) },
    );
  }

  return (
    <>
      <label>
        {fr.tiktok.video}
        <input
          type="file"
          accept="video/mp4,video/quicktime"
          disabled={upload.isPending}
          onChange={choose}
        />
      </label>
      {maxMb !== undefined && (
        <p className="mut">
          {fr.tiktok.maxSize} {maxMb} {fr.tiktok.megabytes}
        </p>
      )}
      {upload.isPending && <p className="note">{fr.tiktok.uploading}</p>}
      {tooLarge && <p className="error">{fr.tiktok.tooLarge}</p>}
      {upload.isError && <p className="error">{upload.error.message}</p>}
    </>
  );
}

function CaptionHelp({ post }: { post: SocialPost }) {
  const propose = useProposeCaption();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const description = String(form.get("description"));
    propose.mutate({ id: post.id, description });
  }

  return (
    <form onSubmit={submit}>
      <label>
        {fr.tiktok.description}
        <textarea name="description" required minLength={3} maxLength={600} />
      </label>
      <button type="submit" disabled={propose.isPending}>
        {propose.isPending ? fr.social.generating : fr.tiktok.propose}
      </button>
      {propose.isError && <p className="error">{propose.error.message}</p>}
    </form>
  );
}

function Draft({ post }: { post: SocialPost }) {
  const editable = EDITABLE.includes(post.status);
  if (!editable) {
    return (
      <Panel title={fr.tiktok.publication}>
        <Pill tone="gold">{fr.social.draftStatus[post.status]}</Pill>
        {post.status === "pending_approval" && (
          <p className="note">{fr.tiktok.submitted}</p>
        )}
        <TikTokActions post={post} />
      </Panel>
    );
  }
  if (!post.media_url) return null;
  return (
    <>
      <Panel title={fr.tiktok.captionHelp}>
        <CaptionHelp post={post} />
        <Claims warnings={post.warnings} />
      </Panel>
      <Panel title={fr.tiktok.publication}>
        <TikTokActions post={post} />
        {/* A new proposal replaces the caption being edited. */}
        <TikTokPublish key={`${post.id}:${post.text}`} post={post} />
      </Panel>
    </>
  );
}

export function TikTokVideo() {
  const [params] = useSearchParams();
  const posts = usePosts();
  const id = params.get("post");
  const post = posts.data?.find(
    (item) => item.id === id && item.platform === "tiktok",
  );

  function content() {
    if (id && !posts.data) return <EmptyState message={fr.tiktok.loading} />;
    if (id && !post) return <EmptyState message={fr.tiktok.notFound} />;
    return (
      <div className="half">
        <Panel title={fr.tiktok.video}>
          {(!post || EDITABLE.includes(post.status)) && (
            <VideoImport post={post} />
          )}
          {post && <PostMedia url={post.media_url} video />}
        </Panel>
        {post && <Draft post={post} />}
      </div>
    );
  }

  return (
    <>
      <PageHeader {...fr.tiktok.page}>
        <Link to="/reseaux">{fr.social.back}</Link>
      </PageHeader>
      {content()}
    </>
  );
}
