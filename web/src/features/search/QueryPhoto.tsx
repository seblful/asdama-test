import type { ToyBox } from "../../api/client";

/** Return a fraction as a CSS percentage. */
function percent(fraction: number): string {
  return `${(fraction * 100).toFixed(2)}%`;
}

/** The photo being searched, with the toys the detector found outlined on it. */
export function QueryPhoto({
  src,
  alt,
  boxes = [],
  scanning = false,
}: {
  src: string;
  alt: string;
  boxes?: readonly ToyBox[];
  scanning?: boolean;
}) {
  return (
    <figure className="relative mx-auto w-fit overflow-hidden rounded-3xl bg-zinc-100 shadow-sm ring-1 ring-zinc-200">
      <img
        src={src}
        alt={alt}
        className="block max-h-[30rem] w-auto max-w-full"
      />
      {boxes.map((box, index) => (
        <div
          // biome-ignore lint/suspicious/noArrayIndexKey: boxes are ranked, not identified
          key={index}
          data-testid="toy-box"
          className="absolute animate-rise rounded-xl border-2 border-white shadow-[0_0_0_1px_rgb(0_0_0/0.25)]"
          style={{
            left: percent(box.left),
            top: percent(box.top),
            width: percent(box.width),
            height: percent(box.height),
            animationDelay: `${index * 80}ms`,
          }}
        >
          <span className="absolute -top-2.5 -left-2.5 grid size-5 place-items-center rounded-full bg-white text-[11px] font-semibold text-zinc-900 shadow ring-1 ring-black/10">
            {index + 1}
          </span>
          <span className="sr-only">игрушка {index + 1}</span>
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
