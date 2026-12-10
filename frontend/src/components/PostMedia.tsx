import fr from "../i18n/fr.json";

type Props = { url: string | null; video: boolean };

export function PostMedia({ url, video }: Props) {
  if (!url) return null;
  if (!video) return <img src={url} alt={fr.social.photoAlt} />;
  return (
    <video
      src={url}
      aria-label={fr.tiktok.preview}
      controls
      playsInline
      preload="metadata"
    />
  );
}
