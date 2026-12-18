import { IconArrowRight } from "../../ui/icons";
import { Spinner } from "../../ui/Spinner";
import { StatusIcon, type Tone } from "../../ui/StatusIcon";

/** What the seam between the photo and the card says. */
export type SeamState =
  | { kind: "idle" }
  | { kind: "pending" }
  | { kind: "error" }
  | { kind: "verdict"; tone: Tone; short: string; title: string };

/**
 * The verdict where the buyer's photo meets the card: a mark and a word, read at
 * a glance; the full verdict is its heading for screen readers.
 */
export function Seam({
  state,
  className = "",
}: {
  state: SeamState;
  className?: string;
}) {
  let mark = (
    <span className="grid size-14 place-items-center rounded-full bg-white text-zinc-400 ring-1 ring-zinc-200">
      <IconArrowRight className="size-5 rotate-90 lg:rotate-0" />
    </span>
  );
  let word = "";
  if (state.kind === "pending") {
    mark = (
      <span className="grid size-14 place-items-center rounded-full bg-white ring-1 ring-zinc-200">
        <Spinner label="Ищем игрушку" />
      </span>
    );
    word = "Ищем…";
  } else if (state.kind === "error") {
    mark = <StatusIcon tone="critical" size="xl" />;
    word = "Ошибка";
  } else if (state.kind === "verdict") {
    mark = <StatusIcon tone={state.tone} size="xl" />;
    word = state.short;
  }
  return (
    <div
      className={`flex items-center justify-center gap-3 lg:flex-col ${className}`}
    >
      <span aria-hidden="true" className="h-px flex-1 bg-zinc-200 lg:hidden" />
      {state.kind === "verdict" ? (
        <h2 className="sr-only">{state.title}</h2>
      ) : null}
      {mark}
      <p
        role="status"
        className="min-h-4 text-xs font-semibold text-zinc-600 lg:text-center"
      >
        {word}
      </p>
      <span aria-hidden="true" className="h-px flex-1 bg-zinc-200 lg:hidden" />
    </div>
  );
}
