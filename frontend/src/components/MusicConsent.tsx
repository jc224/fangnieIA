import fr from "../i18n/fr.json";

// Declarations required by TikTok's content sharing guidelines.
const MUSIC =
  "https://www.tiktok.com/legal/page/global/music-usage-confirmation/en";
const BRANDED = "https://www.tiktok.com/legal/page/global/bc-policy/en";

function Policy({ href, label }: { href: string; label: string }) {
  return (
    <a href={href} target="_blank" rel="noreferrer">
      {label}
    </a>
  );
}

export function MusicConsent({ branded }: { branded: boolean }) {
  return (
    <p className="mut">
      {fr.tiktok.consentStart}{" "}
      {branded && (
        <>
          <Policy href={BRANDED} label={fr.tiktok.brandPolicy} />{" "}
          {fr.tiktok.and}{" "}
        </>
      )}
      <Policy href={MUSIC} label={fr.tiktok.musicPolicy} />.
    </p>
  );
}
