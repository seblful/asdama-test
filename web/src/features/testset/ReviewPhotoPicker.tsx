import { useMemo, useState } from "react";
import type { ReviewPhoto } from "../../api/client";
import { SegmentedControl } from "../../ui/SegmentedControl";
import { interleaveByCard } from "./order";
import { PhotoThumb } from "./PhotoThumb";

type Filter = "all" | "in" | "out" | "several" | "blank";

const FIRST_ROWS = 24;
const PLACEHOLDERS = Array.from({ length: 16 }, (_, i) => `photo-${i}`);

/** A buyer's photo is in the filter by its card's place in the base, or by its scene. */
function passes(photo: ReviewPhoto, filter: Filter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "several":
      return photo.scene === "several_toys";
    case "blank":
      return photo.scene === "no_toy";
    default:
      return (
        photo.scene !== "no_toy" && photo.truth.in_base === (filter === "in")
      );
  }
}

/** What the corner badge of a photo says: no toy, or whether its card is in the base. */
function badgeText(photo: ReviewPhoto): string {
  if (photo.scene === "no_toy") {
    return "не узнать";
  }
  return photo.truth.in_base ? "в базе" : "нет в базе";
}

/** How a photo is read out: its card, and what a right answer for it is. */
function describe(photo: ReviewPhoto): string {
  if (photo.scene === "no_toy") {
    return `${photo.truth.title} — игрушку на фото не узнать`;
  }
  return `${photo.truth.title} — ${
    photo.truth.in_base ? "товар есть в базе" : "товара нет в базе"
  }`;
}

/** The held-out buyer photos to search with, split by whether their toy is in the base. */
export function ReviewPhotoPicker({
  photos,
  selectedId,
  onSelect,
}: {
  photos?: readonly ReviewPhoto[];
  selectedId?: string;
  onSelect: (photo: ReviewPhoto) => void;
}) {
  const [filter, setFilter] = useState<Filter>("all");
  const [expanded, setExpanded] = useState(false);
  const ordered = useMemo(() => interleaveByCard(photos ?? []), [photos]);
  const filtered = ordered.filter((photo) => passes(photo, filter));
  const shown = expanded ? filtered : filtered.slice(0, FIRST_ROWS);
  const count = (key: Filter) =>
    ordered.filter((photo) => passes(photo, key)).length;

  return (
    <section aria-labelledby="review-photos" className="space-y-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-2xl space-y-1.5">
          <h2
            id="review-photos"
            className="text-xl font-semibold tracking-tight"
          >
            Фото покупателей из отзывов
          </h2>
          <p className="text-zinc-500">
            Живые фото из отзывов на Wildberries. В базу они не входят и при
            настройке не использовались; для каждого известно, какой товар
            получил покупатель, а два разметчика проверили, что на фото: одна
            игрушка, несколько, или её не узнать — коробка, пакет, размытый
            кадр.
          </p>
        </div>
        <SegmentedControl
          label="Какие фото показать"
          value={filter}
          onChange={(value) => {
            setFilter(value);
            setExpanded(false);
          }}
          segments={[
            { value: "all", label: "Все", count: ordered.length },
            { value: "in", label: "В базе", count: count("in") },
            { value: "out", label: "Нет в базе", count: count("out") },
            {
              value: "several",
              label: "Несколько игрушек",
              count: count("several"),
            },
            { value: "blank", label: "Не узнать", count: count("blank") },
          ]}
        />
      </div>
      <ul className="grid grid-cols-4 gap-3 sm:grid-cols-6 lg:grid-cols-8">
        {photos === undefined
          ? PLACEHOLDERS.map((slot) => (
              <li
                key={slot}
                className="aspect-square animate-pulse rounded-2xl bg-zinc-200/60"
              />
            ))
          : shown.map((photo) => (
              <li key={photo.id}>
                <button
                  type="button"
                  onClick={() => onSelect(photo)}
                  aria-pressed={photo.id === selectedId}
                  aria-label={describe(photo)}
                  className="group block w-full rounded-2xl"
                >
                  <PhotoThumb
                    photo={photo}
                    selected={photo.id === selectedId}
                    badge={
                      <span className="rounded-lg bg-white/90 px-1.5 py-0.5 text-[10px] font-medium text-zinc-700 shadow-sm backdrop-blur">
                        {badgeText(photo)}
                      </span>
                    }
                  />
                </button>
              </li>
            ))}
      </ul>
      {filtered.length > FIRST_ROWS ? (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setExpanded(!expanded)}
            className="rounded-full bg-white px-5 py-2 text-sm font-medium ring-1 ring-zinc-200 transition hover:bg-zinc-100"
          >
            {expanded ? "Свернуть" : `Показать все ${filtered.length}`}
          </button>
        </div>
      ) : null}
    </section>
  );
}
