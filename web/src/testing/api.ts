import { vi } from "vitest";

/** A canned reply: a JSON body, or a whole Response for anything else. */
type Reply = unknown | Response;

/**
 * Replace `fetch` with canned replies keyed by "METHOD /path", as the app calls
 * them; any other call answers 404. Returns the mock to inspect the calls made.
 */
export function stubApi(routes: Record<string, Reply | (() => Reply)>) {
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const key = `${init?.method ?? "GET"} ${new URL(url, "http://app").pathname}`;
      const route = routes[key];
      if (route === undefined) {
        return Response.json({ detail: `no stub for ${key}` }, { status: 404 });
      }
      const reply = typeof route === "function" ? route() : route;
      return reply instanceof Response ? reply : Response.json(reply);
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
