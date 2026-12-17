import type { ReactNode } from "react";

/** A page's title and the sentence or two that say what the page is for. */
export function PageHeader({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <header className="max-w-3xl space-y-3">
      <h1 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
        {title}
      </h1>
      {children ? (
        <p className="text-lg text-pretty text-zinc-600">{children}</p>
      ) : null}
    </header>
  );
}
