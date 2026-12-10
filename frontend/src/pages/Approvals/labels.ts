import fr from "../../i18n/fr.json";

function label(labels: Record<string, string>, key: string) {
  return labels[key] ?? key;
}

export const actionLabel = (type: string) => label(fr.approvals.actions, type);
export const agentLabel = (agent: string) => label(fr.approvals.agents, agent);
