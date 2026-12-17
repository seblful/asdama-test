import { createRootRoute, Outlet } from "@tanstack/react-router";
import { Footer } from "../features/shell/Footer";
import { Header } from "../features/shell/Header";

export const Route = createRootRoute({ component: RootLayout });

/** The layout every page renders inside. */
function RootLayout() {
  return (
    <div className="flex min-h-dvh flex-col">
      <Header />
      <main className="mx-auto w-full max-w-6xl flex-1 space-y-10 px-5 py-10 sm:px-8 sm:py-14">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}
