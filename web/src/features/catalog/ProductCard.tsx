import type { CatalogCard } from "../../api/client";
import { formatScore } from "../../lib/format";
import { CopyButton } from "../../ui/CopyButton";
import { IconExternal } from "../../ui/icons";

/** Link to the card on Wildberries, opened in a new tab. */
function WildberriesLink({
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
function Article({ nmId }: { nmId: number }) {
  return (
    <span className="inline-flex items-center gap-1 text-sm">
      <span className="text-zinc-500">Артикул</span>
      <span className="font-mono tabular-nums">{nmId}</span>
      <CopyButton text={String(nmId)} label={`Скопировать артикул ${nmId}`} />
    </span>
  );
}

/** What the similarity is, and from where it counts as found when that is known. */
function scoreTitle(accept?: number): string {
  const what = "Насколько фото похоже на карточку";
  return accept === undefined
    ? what
    : `${what}; товар считается найденным от ${formatScore(accept)}`;
}

/**
 * A Wildberries card exactly as the catalog has it: photo, title, article, link.
 * A row in an answer, with the rank and similarity that put it there, measured
 * against the bar for found when given; a tile in the base.
 */
export function ProductCard({
  card,
  layout = "row",
  rank,
  score,
  accept,
  muted = false,
}: {
  card: CatalogCard;
  layout?: "row" | "tile";
  rank?: number;
  score?: number;
  accept?: number;
  muted?: boolean;
}) {
  if (layout === "tile") {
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
  return (
    <article
      className={`flex gap-4 rounded-2xl p-3 ring-1 transition ${
        muted ? "bg-zinc-50 opacity-70 ring-zinc-200" : "bg-white ring-zinc-200"
      }`}
    >
      <img
        src={card.photo_url}
        alt={card.title}
        className="h-32 w-24 shrink-0 rounded-xl bg-zinc-100 object-cover"
      />
      <div className="flex min-w-0 flex-1 flex-col gap-1 py-1">
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-medium tracking-wide text-zinc-400 uppercase">
              {rank === undefined
                ? card.brand
                : `Вариант ${rank} · ${card.brand}`}
            </p>
            <h3 className="mt-0.5 line-clamp-2 leading-snug font-medium">
              {card.title}
            </h3>
          </div>
          {score === undefined ? null : (
            <span
              title={scoreTitle(accept)}
              className="shrink-0 rounded-lg bg-zinc-100 px-2 py-0.5 text-xs whitespace-nowrap text-zinc-500 tabular-nums"
            >
              сходство {formatScore(score)}
            </span>
          )}
        </div>
        <div className="mt-auto flex flex-wrap items-center gap-x-5 gap-y-1">
          <Article nmId={card.nm_id} />
          <WildberriesLink card={card} />
        </div>
      </div>
    </article>
  );
}
