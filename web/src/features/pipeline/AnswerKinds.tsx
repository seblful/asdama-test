import type { PhotoVerdict } from "../../api/client";
import { StatusIcon } from "../../ui/StatusIcon";
import { VERDICTS } from "../search/verdicts";

const ORDER: readonly PhotoVerdict[] = [
  "found",
  "ambiguous",
  "not_found",
  "unclear",
  "no_toy",
];

/** The five answers the last step can give, worded as the search page words them. */
export function AnswerKinds() {
  return (
    <section aria-labelledby="answers" className="space-y-4">
      <h2 id="answers" className="text-xl font-semibold tracking-tight">
        Какие ответы бывают
      </h2>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {ORDER.map((verdict) => (
          <li
            key={verdict}
            className="rounded-3xl bg-white p-5 ring-1 ring-zinc-200"
          >
            <StatusIcon tone={VERDICTS[verdict].tone} />
            <p className="mt-3 font-semibold">{VERDICTS[verdict].title}</p>
            <p className="mt-1 text-sm text-pretty text-zinc-500">
              {VERDICTS[verdict].hint}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
