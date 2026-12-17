import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import type { CatalogCard } from "../../api/client";
import { plural } from "../../lib/format";
import { IconSearch } from "../../ui/icons";
import { ProductCard } from "./ProductCard";
import { cardsQuery } from "./queries";

const CARDS = { one: "карточка", few: "карточки", many: "карточек" };
const PLACEHOLDERS = Array.from({ length: 10 }, (_, i) => `card-${i}`);
const GROUPS = {
  one: "товарная группа",
  few: "товарные группы",
  many: "товарных групп",
};

/** Whether a card's title, brand or article number contains the typed text. */
function matches(card: CatalogCard, text: string): boolean {
  const needle = text.trim().toLowerCase();
  return (
    needle === "" ||
    card.title.toLowerCase().includes(needle) ||
    card.brand.toLowerCase().includes(needle) ||
    String(card.nm_id).includes(needle)
  );
}

/** Every card of the test base, filterable by title or article number. */
export function CatalogBrowser() {
  const { data: cards, isPending, isError, error } = useQuery(cardsQuery);
  const [text, setText] = useState("");
  const shown = useMemo(
    () => (cards ?? []).filter((card) => matches(card, text)),
    [cards, text],
  );

  if (isError) {
    return <p className="text-critical">{error.message}</p>;
  }
  const groups = new Set(cards?.map((card) => card.imt_id)).size;
  return (
    <section className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-zinc-600">
          {isPending ? (
            "Загружаем карточки…"
          ) : (
            <>
              <span className="font-semibold text-zinc-900">
                {cards.length}
              </span>{" "}
              {plural(cards.length, CARDS)} ·{" "}
              <span className="font-semibold text-zinc-900">{groups}</span>{" "}
              {plural(groups, GROUPS)}
            </>
          )}
        </p>
        <label className="relative block sm:w-80">
          <span className="sr-only">Название или артикул</span>
          <IconSearch className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-zinc-400" />
          <input
            type="search"
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="Название или артикул"
            className="w-full rounded-2xl border-0 bg-white py-2.5 pr-4 pl-10 ring-1 ring-zinc-200 transition outline-none placeholder:text-zinc-400 focus:ring-2 focus:ring-zinc-900"
          />
        </label>
      </div>
      {cards && shown.length === 0 ? (
        <p className="rounded-3xl bg-white p-10 text-center text-zinc-500 ring-1 ring-zinc-200">
          Ничего не нашлось по запросу «{text.trim()}»
        </p>
      ) : null}
      <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
        {isPending
          ? PLACEHOLDERS.map((slot) => (
              <li
                key={slot}
                className="aspect-[3/5] animate-pulse rounded-2xl bg-zinc-200/60"
              />
            ))
          : shown.map((card) => (
              <li key={card.nm_id} className="flex">
                <ProductCard card={card} layout="tile" />
              </li>
            ))}
      </ul>
    </section>
  );
}
