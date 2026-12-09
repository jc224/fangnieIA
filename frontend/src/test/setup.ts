import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

window.matchMedia = (query) =>
  ({ matches: false, media: query }) as MediaQueryList;

afterEach(() => {
  cleanup();
  localStorage.clear();
});
