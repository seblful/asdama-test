import type { CatalogCard } from "../../api/client";
import { CopyButton } from "../../ui/CopyButton";
import { IconExternal } from "../../ui/icons";

/** Link to the card on Wildberries, opened in a new tab. */
export function WildberriesLink({
  card,
  compact,
}: {
  card: CatalogCard;
  compact?: boolean;
}) {
  return (
    <a
      href={card.url}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1.5 text-sm font-medium text-zinc-900 underline decoration-zinc-300 underline-offset-4 transition hover:decoration-zinc-900"
    >
      {compact ? "Wildberries" : "Открыть на Wildberries"}
      <IconExternal className="size-3.5" />
    </a>
  );
}

/** The article number, which buyers search Wildberries by, with a copy button. */
export function Article({ nmId }: { nmId: number }) {
  return (
    <span className="inline-flex items-center gap-1 text-sm">
      <span className="text-zinc-500">Артикул</span>
      <span className="font-mono tabular-nums">{nmId}</span>
      <CopyButton text={String(nmId)} label={`Скопировать артикул ${nmId}`} />
    </span>
  );
}

/** A Wildberries card exactly as the catalog has it: photo, title, article, link. */
export function ProductCard({ card }: { card: CatalogCard }) {
  return (
    <article className="group flex flex-col overflow-hidden rounded-2xl bg-white ring-1 ring-zinc-200 transition hover:shadow-lg hover:shadow-zinc-200/70">
      <div className="aspect-[3/4] overflow-hidden bg-zinc-100">
        <img
          src={card.photo_url}
          alt={card.title}
          loading="lazy"
          decoding="async"
          className="size-full object-cover transition duration-300 group-hover:scale-[1.03]"
        />
      </div>
      <div className="flex flex-1 flex-col gap-1.5 p-3.5">
        <p className="text-[11px] font-medium tracking-wide text-zinc-400 uppercase">
          {card.brand}
        </p>
        <h3 className="line-clamp-2 text-sm leading-snug font-medium">
          {card.title}
        </h3>
        <div className="mt-auto flex flex-wrap items-center justify-between gap-x-2 pt-1">
          <Article nmId={card.nm_id} />
          <WildberriesLink card={card} compact />
        </div>
      </div>
    </article>
  );
}
