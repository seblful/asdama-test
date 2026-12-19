/** Keep a score inside the bar, whatever its scale does at the ends. */
function clamp(value: number): number {
  return Math.min(1, Math.max(0, value));
}

/**
 * A score from 0 to 1 as a bar, with a tick where the threshold is: the bar is
 * green from the threshold on, grey below it.
 */
export function ScoreBar({
  value,
  threshold,
  label,
  text,
}: {
  value: number;
  threshold: number | null;
  label: string;
  text: string;
}) {
  const passes = threshold === null || value >= threshold;
  return (
    <div className="mt-1 flex items-center gap-2">
      <meter
        aria-label={label}
        aria-valuetext={text}
        min={0}
        max={1}
        value={clamp(value)}
        data-passes={passes}
        className="sr-only"
      />
      <div
        aria-hidden="true"
        className="relative h-2 flex-1 rounded-full bg-zinc-100"
      >
        <div
          className={`h-full rounded-full transition-[width] duration-500 ${
            passes ? "bg-good" : "bg-zinc-400"
          }`}
          style={{ width: `${clamp(value) * 100}%` }}
        />
        {threshold === null ? null : (
          <div
            data-testid="threshold"
            className="absolute -top-1 -bottom-1 w-0.5 rounded bg-zinc-900"
            style={{ left: `${clamp(threshold) * 100}%` }}
          />
        )}
      </div>
      <span className="w-12 shrink-0 text-right text-xs text-zinc-500 tabular-nums">
        {text}
      </span>
    </div>
  );
}
