import fr from "../i18n/fr.json";

/** What a text promises without the business profile saying so. */
export function Claims({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null;
  return (
    <p className="error" role="alert">
      {fr.claims} {warnings.map((claim) => `« ${claim} »`).join(", ")}
    </p>
  );
}
