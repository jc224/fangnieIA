import fr from "../../i18n/fr.json";

const date = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "Africa/Conakry",
});
const number = new Intl.NumberFormat("fr-FR");

export const formatDate = (value: string) => date.format(new Date(value));
export const formatGnf = (value: number) =>
  `${number.format(value)} ${fr.sales.currency}`;
