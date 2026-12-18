import type { CSSProperties, ReactNode } from "react";
import type { ToyMark } from "./marks";

/** Return a fraction as a CSS percentage. */
function percent(fraction: number): string {
  return `${(fraction * 100).toFixed(2)}%`;
}

/** Place a box over the photo, in fractions of its width and height. */
function placed(mark: ToyMark, index: number): CSSProperties {
  return {
    left: percent(mark.box.left),
    top: percent(mark.box.top),
    width: percent(mark.box.width),
    height: percent(mark.box.height),
    animationDelay: `${index * 80}ms`,
  };
}

/**
 * The photo being searched, with its toys outlined and numbered as the answer
 * lists them; toys that match no card are dashed. It fits a size container such as
 * `PhotoFrame`. When several toys have cards, a click on a box picks whose card
 * is shown, and the other boxes fade.
 */
export function QueryPhoto({
  src,
  alt,
  marks = [],
  scanning = false,
  selected,
  onPick,
}: {
  src: string;
  alt: string;
  marks?: readonly ToyMark[];
  scanning?: boolean;
  selected?: string;
  onPick?: (label: string) => void;
}) {
  const choosing =
    onPick !== undefined && marks.filter((mark) => mark.matched).length > 1;
  return (
    <figure className="relative w-fit">
      <img
        src={src}
        alt={alt}
        className="block max-h-[100cqh] max-w-[100cqw]"
      />
      {marks.map((mark, index) => {
        const faded = choosing && mark.matched && mark.label !== selected;
        const className = `absolute animate-rise rounded-xl border-2 shadow-[0_0_0_1px_rgb(0_0_0/0.25)] transition ${
          mark.matched ? "border-white" : "border-dashed border-white/80"
        } ${faded ? "opacity-40 hover:opacity-100" : ""}`;
        const content: ReactNode = (
          <>
            <span
              className={`absolute top-1 left-1 grid size-5 place-items-center rounded-full text-[11px] font-semibold shadow ring-1 ring-black/10 ${
                mark.matched
                  ? "bg-white text-zinc-900"
                  : "bg-zinc-700 text-white"
              }`}
            >
              {mark.label}
            </span>
            <span className="sr-only">
              {mark.matched
                ? `игрушка ${mark.label}`
                : "игрушка, не похожая ни на одну карточку базы"}
            </span>
          </>
        );
        return choosing && mark.matched ? (
          <button
            // biome-ignore lint/suspicious/noArrayIndexKey: marks are ordered, not identified
            key={index}
            type="button"
            data-testid="toy-box"
            aria-pressed={mark.label === selected}
            aria-label={`Показать карточку игрушки ${mark.label}`}
            onClick={() => onPick(mark.label)}
            className={`${className} cursor-pointer`}
            style={placed(mark, index)}
          >
            {content}
          </button>
        ) : (
          <div
            // biome-ignore lint/suspicious/noArrayIndexKey: marks are ordered, not identified
            key={index}
            data-testid="toy-box"
            className={className}
            style={placed(mark, index)}
          >
            {content}
          </div>
        );
      })}
      {scanning ? (
        <div aria-hidden="true" className="absolute inset-0 overflow-hidden">
          <div className="absolute inset-0 bg-zinc-950/25" />
          <div className="absolute inset-x-0 top-0 h-1/3 animate-scan">
            <div className="h-full bg-linear-to-b from-transparent to-white/45" />
            <div className="h-0.5 bg-white shadow-[0_0_16px_4px_rgb(255_255_255/0.8)]" />
          </div>
        </div>
      ) : null}
    </figure>
  );
}
