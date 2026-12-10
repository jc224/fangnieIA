import type { ChangeEvent } from "react";
import { Link } from "react-router-dom";
import {
  useAttachPhoto,
  useSubmitPost,
  type SocialPost,
} from "../../api/hooks/useContent";
import { useSocialAccounts } from "../../api/hooks/useSocial";
import fr from "../../i18n/fr.json";
import { TikTokActions } from "./TikTokActions";

const EDITABLE: SocialPost["status"][] = ["draft", "rejected", "failed"];

export function PostActions({ post }: { post: SocialPost }) {
  const accounts = useSocialAccounts();
  const submit = useSubmitPost();
  const photo = useAttachPhoto();
  const pages = (accounts.data ?? []).filter((a) => a.platform === "facebook");

  if (post.status === "pending_approval") {
    return <Link to="/validations">{fr.social.toValidate}</Link>;
  }
  if (post.platform === "tiktok") {
    return <TikTokActions post={post} />;
  }
  if (!EDITABLE.includes(post.status)) {
    return null;
  }

  function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (file) photo.mutate({ id: post.id, file });
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const account = form.get("account");
        submit.mutate({
          id: post.id,
          accountId: account ? String(account) : undefined,
        });
      }}
    >
      {post.status === "failed" && (
        <p className="error">{fr.social.checkPage}</p>
      )}
      <label>
        {fr.social.photo}
        <input type="file" accept="image/jpeg,image/png" onChange={upload} />
      </label>
      {pages.length > 1 && (
        <label>
          {fr.social.page}
          <select name="account">
            {pages.map((page) => (
              <option key={page.id} value={page.id}>
                {page.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <button
        type="submit"
        className="pri sm"
        disabled={submit.isPending || photo.isPending}
      >
        {fr.social.submit}
      </button>
      {photo.isError && <p className="error">{photo.error.message}</p>}
      {submit.isError && <p className="error">{submit.error.message}</p>}
    </form>
  );
}
