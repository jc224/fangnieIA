import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AGENT_PAGES, STEERING_PAGES } from "./layout/navigation";
import { Shell } from "./layout/Shell";
import { ComingSoon } from "./pages/ComingSoon/ComingSoon";
import { Home } from "./pages/Home/Home";

const queryClient = new QueryClient();

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<Shell />}>
            {[...AGENT_PAGES, ...STEERING_PAGES].map(({ key, path }) => (
              <Route
                key={key}
                path={path}
                element={key === "home" ? <Home /> : <ComingSoon page={key} />}
              />
            ))}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
