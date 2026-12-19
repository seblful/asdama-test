import { useEffect, useRef, useState } from "react";
import type { Outcome, ReviewPhoto } from "../../api/client";
import { SegmentedControl } from "../../ui/SegmentedControl";
import { StatusIcon } from "../../ui/StatusIcon";
import { interleaveByCard } from "./order";
import { IN_BASE, NOT_IN_BASE, OUTCOMES } from "./outcomes";
import { PhotoThumb } from "./PhotoThumb";

// Eight rows of photos at most until asked for all, so the page has an end.
const FIRST_PHOTOS = 32;

/**
 * Every held-out photo with how its answer was judged, filtered by outcome;
 * a click searches the photo.
 */
export function AnswerGallery({
  photos,
  outcome: initial = "all",
  selectedId,
  onSelect,
}: {
  photos: readonly ReviewPhoto[];
  outcome?: Outcome | "all";
  selectedId?: string;
  onSelect: (photo: ReviewPhoto) => void;
}) {
  const [outcome, setOutcome] = useState(initial);
  const [expanded, setExpanded] = useState(false);
  const section = useRef<HTMLElement>(null);

  // Arriving with an outcome picked elsewhere: those photos are what was asked for.
  useEffect(() => {
    if (initial !== "all") {
      section.current?.scrollIntoView({ block: "start" });
    }
  }, [initial]);

  const counts = (key: Outcome) =>
    photos.filter((photo) => photo.outcome === key).length;
  const shown = interleaveByCard(photos).filter(
    (photo) => outcome === "all" || photo.outcome === outcome,
  );
  const visible = expanded ? shown : shown.slice(0, FIRST_PHOTOS);

  function filter(picked: Outcome | "all") {
    setOutcome(picked);
    setExpanded(false);
  }

  return (
    <section
      ref={section}
      aria-labelledby="gallery"
      className="scroll-mt-24 space-y-5"
    >
      <div className="space-y-1">
        <h2 id="gallery" className="text-lg font-semibold">
          Каждый ответ
        </h2>
        <p className="text-sm text-zinc-500">
          Все фото из проверки, ошибки тоже. Нажмите на фото, чтобы посмотреть
          ответ программы.
        </p>
      </div>
      <SegmentedControl
        label="Какие ответы показать"
        value={outcome}
        onChange={filter}
        segments={[
          { value: "all", label: "Все", count: photos.length },
          ...[...IN_BASE, ...NOT_IN_BASE].map((key) => ({
            value: key,
            label: OUTCOMES[key].label,
            count: counts(key),
          })),
        ]}
      />
      <ul className="grid grid-cols-4 gap-3 sm:grid-cols-6 lg:grid-cols-8">
        {visible.map((photo) => (
          <li key={photo.id}>
            <button
              type="button"
              onClick={() => onSelect(photo)}
              aria-pressed={photo.id === selectedId}
              className="group block w-full rounded-2xl"
              aria-label={`${photo.truth.title} — ${
                photo.outcome ? OUTCOMES[photo.outcome].label : "без оценки"
              }`}
              title={
                photo.outcome ? OUTCOMES[photo.outcome].verdict : undefined
              }
            >
              <PhotoThumb
                photo={photo}
                selected={photo.id === selectedId}
                badge={
                  photo.outcome ? (
                    <StatusIcon tone={OUTCOMES[photo.outcome].tone} />
                  ) : null
                }
              />
            </button>
          </li>
        ))}
      </ul>
      {shown.length > FIRST_PHOTOS ? (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setExpanded(!expanded)}
            className="rounded-full bg-white px-5 py-2 text-sm font-medium ring-1 ring-zinc-200 transition hover:bg-zinc-100"
          >
            {expanded ? "Свернуть" : `Показать все ${shown.length}`}
          </button>
        </div>
      ) : null}
    </section>
  );
}
