import { Link } from "@tanstack/react-router";
import type { ReviewPhoto } from "../../api/client";
import { IconArrowRight } from "../../ui/icons";
import { pickExamples } from "./examples";

const PLACEHOLDERS = ["a", "b", "c", "d", "e"];

/**
 * Before any search: a buyer's photo for each kind of answer, searched on a click,
 * so every answer can be seen before bringing a photo of one's own.
 */
export function ExamplePhotos({
  photos,
  onSelect,
}: {
  photos?: readonly ReviewPhoto[];
  onSelect: (photo: ReviewPhoto) => void;
}) {
  const examples = photos ? pickExamples(photos) : [];
  return (
    <div>
      <h2 className="text-lg font-semibold">Посмотрите на примерах</h2>
      <p className="mt-1 text-sm text-pretty text-zinc-500">
        Фото покупателей из отзывов на Wildberries: нажмите — ответ появится
        здесь. Или загрузите своё фото.
      </p>
      <ul className="mt-4 divide-y divide-zinc-100">
        {photos === undefined
          ? PLACEHOLDERS.map((slot) => (
              <li key={slot} className="flex items-center gap-4 py-3">
                <span className="size-14 animate-pulse rounded-xl bg-zinc-100" />
                <span className="h-4 w-1/2 animate-pulse rounded bg-zinc-100" />
              </li>
            ))
          : examples.map((example) => (
              <li key={example.photo.id} className="py-1">
                <button
                  type="button"
                  onClick={() => onSelect(example.photo)}
                  className="group -mx-2 flex w-[calc(100%+1rem)] items-center gap-4 rounded-2xl px-2 py-2 text-left transition hover:bg-zinc-50"
                >
                  <img
                    src={example.photo.image_url}
                    alt=""
                    className="size-14 shrink-0 rounded-xl bg-zinc-100 object-cover ring-1 ring-zinc-200"
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{example.title}</span>
                    <span className="block text-sm text-pretty text-zinc-500">
                      {example.text}
                    </span>
                  </span>
                  <IconArrowRight className="size-4 shrink-0 text-zinc-300 transition group-hover:translate-x-0.5 group-hover:text-zinc-900" />
                </button>
              </li>
            ))}
      </ul>
      <p className="mt-4 text-sm text-zinc-500">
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
  );
}
