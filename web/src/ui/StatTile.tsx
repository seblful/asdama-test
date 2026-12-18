import { StatusIcon, type Tone } from "./StatusIcon";

/**
 * One headline number with what it counts and, optionally, how to read it and
 * whether it counts right answers or errors.
 */
export function StatTile({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: Tone;
}) {
  return (
    <div className="rounded-3xl bg-white p-6 ring-1 ring-zinc-200">
      <p className="flex items-center gap-2 text-sm text-zinc-500">
        {tone ? <StatusIcon tone={tone} size="sm" /> : null}
        {label}
      </p>
      <p className="mt-2 text-4xl font-semibold tracking-tight">{value}</p>
      {hint ? <p className="mt-2 text-sm text-zinc-500">{hint}</p> : null}
    </div>
  );
}
