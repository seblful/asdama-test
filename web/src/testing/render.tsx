import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  RouterProvider,
} from "@tanstack/react-router";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";

/** Return a fresh query cache, with retries off so failures show at once. */
function testQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

/** Render inside a fresh query cache. */
export function renderWithQueries(ui: ReactNode) {
  return render(
    <QueryClientProvider client={testQueryClient()}>{ui}</QueryClientProvider>,
  );
}

/**
 * Render inside a query cache and a router that knows the app's pages, so links
 * resolve; `router` shows where they lead.
 */
export function renderWithRouter(ui: ReactNode, path = "/") {
  const root = createRootRoute({
    component: () => (
      <>
        {ui}
        <Outlet />
      </>
    ),
  });
  const pages = ["/", "/how", "/base", "/check"].map((page) =>
    createRoute({ getParentRoute: () => root, path: page }),
  );
  const router = createRouter({
    routeTree: root.addChildren(pages),
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  const result = render(
    <QueryClientProvider client={testQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { ...result, router };
}
