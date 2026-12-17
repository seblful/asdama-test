import type { ReactNode } from "react";
import type { ReviewPhoto } from "../../api/client";

/** A square preview of a review photo, with a badge in its corner. */
export function PhotoThumb({
  photo,
  selected = false,
  badge,
}: {
  photo: ReviewPhoto;
  selected?: boolean;
  badge?: ReactNode;
}) {
  return (
    <span
      className={`relative block aspect-square overflow-hidden rounded-2xl bg-zinc-100 transition ${
        selected
          ? "ring-2 ring-zinc-900 ring-offset-2 ring-offset-zinc-50"
          : "ring-1 ring-zinc-200 group-hover:ring-zinc-400"
      }`}
    >
      <img
        src={photo.image_url}
        alt={`Фото покупателя: ${photo.truth.title}`}
        loading="lazy"
        decoding="async"
        className="size-full object-cover transition duration-300 group-hover:scale-105"
      />
      {badge ? (
        <span className="absolute bottom-1.5 left-1.5">{badge}</span>
      ) : null}
    </span>
  );
}
