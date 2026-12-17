/** One choice of a segmented control, with an optional count beside its label. */
export interface Segment<T extends string> {
  value: T;
  label: string;
  count?: number;
}

/** Pick one of a few mutually exclusive filters, shown side by side as pills. */
export function SegmentedControl<T extends string>({
  label,
  segments,
  value,
  onChange,
}: {
  label: string;
  segments: readonly Segment<T>[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <fieldset className="inline-flex flex-wrap gap-1 rounded-2xl bg-zinc-200/60 p-1">
      <legend className="sr-only">{label}</legend>
      {segments.map((segment) => {
        const active = segment.value === value;
        return (
          <button
            key={segment.value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(segment.value)}
            className={`rounded-xl px-3 py-1.5 text-sm font-medium transition ${
              active
                ? "bg-white text-zinc-900 shadow-sm"
                : "text-zinc-600 hover:text-zinc-900"
            }`}
          >
            {segment.label}
            {segment.count === undefined ? null : (
              <>
                {" "}
                <span className="ml-0.5 text-zinc-400 tabular-nums">
                  {segment.count}
                </span>
              </>
            )}
          </button>
        );
      })}
    </fieldset>
  );
}
