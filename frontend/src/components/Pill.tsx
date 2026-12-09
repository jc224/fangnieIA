import type { ReactNode } from "react";

export function Pill({
  tone,
  children,
}: {
  tone?: "gold" | "red" | "grn";
  children: ReactNode;
}) {
  return <span className={tone ? `pill ${tone}` : "pill"}>{children}</span>;
}
