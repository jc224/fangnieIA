import { useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AGENT_PAGES, STEERING_PAGES, type PageKey } from "./layout/navigation";
import { OwnerOnly, RequireAuth } from "./layout/guards";
import { Shell } from "./layout/Shell";
import { ComingSoon } from "./pages/ComingSoon/ComingSoon";
import { Home } from "./pages/Home/Home";
import { Login } from "./pages/Login/Login";

function pageElement(key: PageKey) {
  return key === "home" ? <Home /> : <ComingSoon page={key} />;
}

export default function App() {
  const [queryClient] = useState(() => new QueryClient());

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/connexion" element={<Login />} />
          <Route element={<RequireAuth />}>
            <Route element={<Shell />}>
              {[...AGENT_PAGES, ...STEERING_PAGES].map(
                ({ key, path, ownerOnly }) => (
                  <Route
                    key={key}
                    path={path}
                    element={
                      ownerOnly ? (
                        <OwnerOnly>{pageElement(key)}</OwnerOnly>
                      ) : (
                        pageElement(key)
                      )
                    }
                  />
                ),
              )}
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
