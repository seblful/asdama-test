import type { ReactNode } from "react";

/** The small caps line above a frame, naming what is in it. */
export function FrameLabel({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <p
      className={`text-xs font-medium tracking-wide text-zinc-400 uppercase ${className}`}
    >
      {children}
    </p>
  );
}

/**
 * A 3:4 frame, the shape of a Wildberries card photo, so a buyer's photo and a card
 * sit side by side at the same size. It is a size container: a photo inside fits
 * itself with `max-h-[100cqh] max-w-[100cqw]` and keeps its own proportions.
 * Dashed, it is a place where something will appear.
 */
export function PhotoFrame({
  dashed = false,
  children,
}: {
  dashed?: boolean;
  children?: ReactNode;
}) {
  return (
    <div
      className={`relative grid aspect-[3/4] w-full place-items-center overflow-hidden rounded-3xl [container-type:size] ${
        dashed
          ? "border-2 border-dashed border-zinc-300"
          : "bg-white ring-1 ring-zinc-200"
      }`}
    >
      {children}
    </div>
  );
}
