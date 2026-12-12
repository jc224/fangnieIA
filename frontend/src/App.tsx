import { useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AGENT_PAGES, STEERING_PAGES, type PageKey } from "./layout/navigation";
import { Allowed, RequireAuth } from "./layout/guards";
import { Shell } from "./layout/Shell";
import { Approvals } from "./pages/Approvals/Approvals";
import { ComingSoon } from "./pages/ComingSoon/ComingSoon";
import { Costs } from "./pages/Costs/Costs";
import { Home } from "./pages/Home/Home";
import { Login } from "./pages/Login/Login";
import { Catalog } from "./pages/Sales/Catalog";
import { Sales } from "./pages/Sales/Sales";
import { Settings } from "./pages/Social/Settings";
import { Social } from "./pages/Social/Social";
import { TikTokVideo } from "./pages/Social/TikTokVideo";
import { Subscription } from "./pages/Subscription/Subscription";
import { Tracking } from "./pages/Tracking/Tracking";

const PAGES: Partial<Record<PageKey, ReactNode>> = {
  home: <Home />,
  social: <Social />,
  sales: <Sales />,
  tracking: <Tracking />,
  approvals: <Approvals />,
  subscription: <Subscription />,
  admin: <Costs />,
};

export default function App() {
  const [queryClient] = useState(() => new QueryClient());

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/connexion" element={<Login />} />
          <Route element={<RequireAuth />}>
            <Route element={<Shell />}>
              {[...AGENT_PAGES, ...STEERING_PAGES].map((entry) => (
                <Route
                  key={entry.key}
                  path={entry.path}
                  element={
                    <Allowed entry={entry}>
                      {PAGES[entry.key] ?? <ComingSoon page={entry.key} />}
                    </Allowed>
                  }
                />
              ))}
              <Route path="/reseaux/reglages" element={<Settings />} />
              <Route path="/reseaux/video" element={<TikTokVideo />} />
              <Route path="/vente/catalogue" element={<Catalog />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
