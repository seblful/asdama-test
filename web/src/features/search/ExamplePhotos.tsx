import { Link } from "@tanstack/react-router";
import type { ReviewPhoto } from "../../api/client";
import { pickExamples } from "./examples";

const PLACEHOLDERS = ["a", "b", "c", "d", "e"];

/**
 * A buyer's photo for each kind of answer, searched on a click; they stay below
 * the answer, the one shown marked, so the next can be opened straight away.
 */
export function ExamplePhotos({
  photos,
  selectedId,
  onSelect,
}: {
  photos?: readonly ReviewPhoto[];
  selectedId?: string;
  onSelect: (photo: ReviewPhoto) => void;
}) {
  const examples = photos ? pickExamples(photos) : [];
  return (
    <section aria-labelledby="examples" className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 id="examples" className="text-lg font-semibold">
          Посмотрите на примерах
        </h2>
        <p className="text-sm text-zinc-500">
          Ошибки тоже бывают: все ответы —{" "}
          <Link
            to="/check"
            className="font-medium text-zinc-900 underline decoration-zinc-300 underline-offset-4 hover:decoration-zinc-900"
          >
            на странице «Точность»
          </Link>
          .
        </p>
      </div>
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {photos === undefined
          ? PLACEHOLDERS.map((slot) => (
              <li
                key={slot}
                className="aspect-[4/5] animate-pulse rounded-2xl bg-zinc-200/60"
              />
            ))
          : examples.map((example) => (
              <li key={example.photo.id} className="flex">
                <button
                  type="button"
                  onClick={() => onSelect(example.photo)}
                  aria-pressed={example.photo.id === selectedId}
                  className={`group flex w-full flex-col rounded-2xl bg-white p-2 pb-3 text-left transition hover:shadow-lg hover:shadow-zinc-200/70 ${
                    example.photo.id === selectedId
                      ? "ring-2 ring-zinc-900"
                      : "ring-1 ring-zinc-200 hover:ring-zinc-300"
                  }`}
                >
                  <span className="block aspect-square overflow-hidden rounded-xl bg-zinc-100">
                    <img
                      src={example.photo.image_url}
                      alt=""
                      className="size-full object-cover transition duration-300 group-hover:scale-105"
                    />
                  </span>
                  <span className="mt-2.5 block px-1 text-sm font-medium">
                    {example.title}
                  </span>
                  <span className="mt-0.5 block px-1 text-xs text-pretty text-zinc-500">
                    {example.text}
                  </span>
                </button>
              </li>
            ))}
      </ul>
    </section>
  );
}
