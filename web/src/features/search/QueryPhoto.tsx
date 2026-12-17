import type { ToyMark } from "./marks";

/** Return a fraction as a CSS percentage. */
function percent(fraction: number): string {
  return `${(fraction * 100).toFixed(2)}%`;
}

/**
 * The photo being searched, with its toys outlined and numbered as the answer
 * lists them; toys that match no card are dashed.
 */
export function QueryPhoto({
  src,
  alt,
  marks = [],
  scanning = false,
}: {
  src: string;
  alt: string;
  marks?: readonly ToyMark[];
  scanning?: boolean;
}) {
  return (
    <figure className="relative mx-auto w-fit overflow-hidden rounded-3xl bg-zinc-100 shadow-sm ring-1 ring-zinc-200">
      <img
        src={src}
        alt={alt}
        className="block max-h-[30rem] w-auto max-w-full"
      />
      {marks.map((mark, index) => (
        <div
          // biome-ignore lint/suspicious/noArrayIndexKey: marks are ordered, not identified
          key={index}
          data-testid="toy-box"
          className={`absolute animate-rise rounded-xl border-2 shadow-[0_0_0_1px_rgb(0_0_0/0.25)] ${
            mark.matched ? "border-white" : "border-dashed border-white/80"
          }`}
          style={{
            left: percent(mark.box.left),
            top: percent(mark.box.top),
            width: percent(mark.box.width),
            height: percent(mark.box.height),
            animationDelay: `${index * 80}ms`,
          }}
        >
          <span
            className={`absolute -top-2.5 -left-2.5 grid size-5 place-items-center rounded-full text-[11px] font-semibold shadow ring-1 ring-black/10 ${
              mark.matched ? "bg-white text-zinc-900" : "bg-zinc-700 text-white"
            }`}
          >
            {mark.label}
          </span>
          <span className="sr-only">
            {mark.matched
              ? `игрушка ${mark.label}`
              : "игрушка, не похожая ни на одну карточку базы"}
          </span>
        </div>
      ))}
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
