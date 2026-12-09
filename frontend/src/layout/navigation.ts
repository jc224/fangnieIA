import fr from "../i18n/fr.json";

export type PageKey = keyof typeof fr.pages;

type NavEntry = { key: PageKey; path: string };

export const AGENT_PAGES: NavEntry[] = [
  { key: "home", path: "/" },
  { key: "social", path: "/reseaux" },
  { key: "sales", path: "/vente" },
  { key: "appointments", path: "/rdv" },
  { key: "specs", path: "/cdc" },
  { key: "support", path: "/support" },
  { key: "tracking", path: "/suivi" },
  { key: "voice", path: "/vocal" },
];

export const STEERING_PAGES: NavEntry[] = [
  { key: "approvals", path: "/validations" },
  { key: "models", path: "/modeles" },
  { key: "subscription", path: "/abonnement" },
];
