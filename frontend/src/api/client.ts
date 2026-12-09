import createClient from "openapi-fetch";
import type { paths } from "./schema";

export const api = createClient<paths>();

let csrfToken = "";

export function setCsrfToken(token: string) {
  csrfToken = token;
}

api.use({
  onRequest({ request }) {
    if (request.method !== "GET") {
      request.headers.set("X-CSRF-Token", csrfToken);
    }
    return request;
  },
});
