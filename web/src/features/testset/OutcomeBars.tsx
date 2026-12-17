import type { EvaluationSummary, Outcome } from "../../api/client";
import { formatPercent } from "../../lib/format";
import { StatusIcon, type Tone } from "../../ui/StatusIcon";
import { IN_BASE, NOT_IN_BASE, OUTCOMES } from "./outcomes";

const FILL: Record<Tone, string> = {
  good: "bg-good text-white",
  warning: "bg-warning text-zinc-950",
  serious: "bg-serious text-white",
  critical: "bg-critical text-white",
  neutral: "bg-zinc-300 text-zinc-900",
};

// A block narrower than this share of the bar has no room for its percentage.
const LABEL_FROM = 0.08;

const GROUPS = [
  {
    title: "Товар есть в базе",
    goal: "Программа должна найти карточку покупателя",
    total: (summary: EvaluationSummary) => summary.photos_in_base,
    outcomes: IN_BASE,
  },
  {
    title: "Товара нет в базе",
    goal: "Программа должна сообщить, что товара нет",
    total: (summary: EvaluationSummary) => summary.photos_not_in_base,
    outcomes: NOT_IN_BASE,
  },
] as const;

/**
 * Two segmented bars, one per kind of photo, each split by how its answers were
 * judged. A block or legend entry picks that outcome; picking it again clears it.
 */
export function OutcomeBars({
  summary,
  selected,
  onSelect,
}: {
  summary: EvaluationSummary;
  selected?: Outcome;
  onSelect: (outcome: Outcome | undefined) => void;
}) {
  const toggle = (outcome: Outcome) =>
    onSelect(outcome === selected ? undefined : outcome);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {GROUPS.map((group) => {
        const total = group.total(summary);
        return (
          <section
            key={group.title}
            aria-label={group.title}
            className="rounded-3xl bg-white p-6 ring-1 ring-zinc-200"
          >
            <div className="flex items-baseline justify-between gap-4">
              <h3 className="font-semibold">{group.title}</h3>
              <p className="text-sm text-zinc-500 tabular-nums">{total} фото</p>
            </div>
            <p className="mt-0.5 text-sm text-zinc-500">{group.goal}</p>
            <div className="mt-5 flex h-7 gap-0.5">
              {group.outcomes
                .filter((outcome) => summary[outcome] > 0)
                .map((outcome) => {
                  const { label, tone } = OUTCOMES[outcome];
                  const share = summary[outcome] / total;
                  const dimmed = selected !== undefined && selected !== outcome;
                  return (
                    <button
                      key={outcome}
                      type="button"
                      aria-label={`${label}: ${summary[outcome]} фото, ${formatPercent(share)}`}
                      aria-pressed={selected === outcome}
                      onClick={() => toggle(outcome)}
                      style={{ flex: `${summary[outcome]} 1 0%` }}
                      className={`group relative min-w-1.5 rounded transition ${FILL[tone]} ${
                        dimmed ? "opacity-30" : "hover:brightness-95"
                      }`}
                    >
                      {share >= LABEL_FROM ? (
                        <span className="absolute inset-y-0 left-2 flex items-center text-xs font-semibold tabular-nums">
                          {formatPercent(share)}
                        </span>
                      ) : null}
                      <span
                        aria-hidden="true"
                        className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 hidden -translate-x-1/2 rounded-lg bg-zinc-900 px-2.5 py-1.5 text-xs whitespace-nowrap text-white shadow-lg group-hover:block group-focus-visible:block"
                      >
                        {label}: {summary[outcome]} фото ·{" "}
                        {formatPercent(share)}
                      </span>
                    </button>
                  );
                })}
            </div>
            <ul className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm">
              {group.outcomes.map((outcome) => (
                <li key={outcome}>
                  <button
                    type="button"
                    onClick={() => toggle(outcome)}
                    className={`flex items-center gap-2 rounded-lg transition ${
                      selected !== undefined && selected !== outcome
                        ? "opacity-50"
                        : ""
                    }`}
                  >
                    <StatusIcon tone={OUTCOMES[outcome].tone} size="sm" />
                    {OUTCOMES[outcome].label}
                    <span className="text-zinc-500 tabular-nums">
                      {summary[outcome]}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
