import type { ReactNode } from "react";
import { LogoutButton } from "./LogoutButton";
import { ThemeToggle } from "./ThemeToggle";

type Props = { title: string; subtitle: string; children?: ReactNode };

export function PageHeader({ title, subtitle, children }: Props) {
  return (
    <div className="top">
      <div>
        <h1>{title}</h1>
        <p className="mut" style={{ margin: "6px 0 0" }}>
          {subtitle}
        </p>
      </div>
      <div className="row">
        {children}
        <ThemeToggle />
        <LogoutButton />
      </div>
    </div>
  );
}
