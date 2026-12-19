import { Link } from "@tanstack/react-router";
import { IconSearch } from "../../ui/icons";

const PAGES = [
  { to: "/", label: "Поиск" },
  { to: "/how", label: "Как работает" },
  { to: "/base", label: "База товаров" },
  { to: "/check", label: "Точность" },
] as const;

/** The bar on every page: what the app is, and its pages. */
export function Header() {
  return (
    <header className="sticky top-0 z-20 border-b border-zinc-200/80 bg-zinc-100/80 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4 sm:gap-6 sm:px-8">
        <Link
          to="/"
          className="flex items-center gap-2.5 font-semibold tracking-tight"
        >
          <span className="grid size-8 place-items-center rounded-xl bg-zinc-900 text-white">
            <IconSearch className="size-4" />
          </span>
          {/* Below 420px the pages need the room; the name stays for screen readers. */}
          <span className="sr-only min-[420px]:not-sr-only">
            ASDAMA{" "}
            <span className="hidden font-normal text-zinc-500 sm:inline">
              · поиск по фото
            </span>
          </span>
        </Link>
        <nav
          aria-label="Разделы"
          className="flex items-center gap-0.5 rounded-full bg-zinc-200/70 p-1"
        >
          {PAGES.map((page) => (
            <Link
              key={page.to}
              to={page.to}
              activeOptions={{ exact: true, includeSearch: false }}
              className="rounded-full px-2.5 py-1.5 text-sm font-medium whitespace-nowrap transition sm:px-3.5"
              activeProps={{
                className: "bg-white text-zinc-900 shadow-sm",
                "aria-current": "page",
              }}
              inactiveProps={{ className: "text-zinc-600 hover:text-zinc-900" }}
            >
              {page.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
