/** A small spinning ring for work measured in seconds. */
export function Spinner({ label }: { label: string }) {
  return (
    <span
      role="progressbar"
      aria-label={label}
      className="inline-block size-5 animate-spin rounded-full border-2 border-zinc-200 border-t-zinc-900"
    />
  );
}
