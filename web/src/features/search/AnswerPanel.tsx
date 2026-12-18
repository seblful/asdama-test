import type { ReactNode } from "react";
import type { Match, SearchAnswer, Verdict } from "../../api/client";
import { formatDuration, formatScore, plural } from "../../lib/format";
import { IconAlert } from "../../ui/icons";
import { Spinner } from "../../ui/Spinner";
import { StatusIcon } from "../../ui/StatusIcon";
import { ProductCard } from "../catalog/ProductCard";
import { toyCount } from "./marks";
import { OTHER_TOY, VERDICTS } from "./verdicts";

const TOYS = { one: "игрушка", few: "игрушки", many: "игрушек" };
const STRANGERS = {
  one: "игрушка не похожа",
  few: "игрушки не похожи",
  many: "игрушек не похожи",
};

/** While the search runs: what it is doing, and room held for the answer. */
function Searching() {
  return (
    <div>
      <div className="flex items-center gap-3">
        <Spinner label="Ищем игрушку" />
        <p className="text-lg font-semibold">Ищем игрушку на фото…</p>
      </div>
      <p className="mt-1 text-sm text-zinc-500">
        Находим игрушки на фото и сравниваем каждую с карточками базы.
      </p>
      <div className="mt-6 space-y-3">
        {[0, 1].map((row) => (
          <div
            key={row}
            className="flex animate-pulse gap-4 rounded-2xl p-3 ring-1 ring-zinc-100"
          >
            <div className="h-32 w-24 rounded-xl bg-zinc-100" />
            <div className="flex-1 space-y-3 py-2">
              <div className="h-3 w-1/4 rounded bg-zinc-100" />
              <div className="h-4 w-3/4 rounded bg-zinc-100" />
              <div className="h-3 w-1/3 rounded bg-zinc-100" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** The cards one toy may be: one if found, up to three ranked if not certain. */
function MatchList({
  matches,
  accept,
}: {
  matches: readonly Match[];
  accept: number;
}) {
  return (
    <ol className="mt-3 space-y-3">
      {matches.map((match, index) => (
        <li key={match.card.nm_id}>
          <ProductCard
            card={match.card}
            score={match.score}
            accept={accept}
            rank={matches.length > 1 ? index + 1 : undefined}
          />
        </li>
      ))}
    </ol>
  );
}

/** A numbered toy of the photo, as its box on the photo is numbered. */
function ToyHeading({ number, verdict }: { number: number; verdict: Verdict }) {
  return (
    <h3 className="flex items-center gap-2 text-sm font-medium text-zinc-600">
      <span className="grid size-6 place-items-center rounded-full bg-zinc-900 text-xs font-semibold text-white">
        {number}
      </span>
      Игрушка {number} — {OTHER_TOY[verdict].label}
      <StatusIcon tone={OTHER_TOY[verdict].tone} size="sm" />
    </h3>
  );
}

/** The verdict, the cards behind it, and the nearest card when none qualified. */
function Answer({ answer }: { answer: SearchAnswer }) {
  const verdict = VERDICTS[answer.verdict];
  const toys = toyCount(answer);
  const several = answer.others.length > 0;
  const strangers = answer.unmatched.length;
  return (
    <div className="animate-rise">
      <div className="flex items-start gap-4">
        <StatusIcon tone={verdict.tone} size="lg" />
        <div className="min-w-0">
          <h2 className="text-2xl font-semibold tracking-tight">
            {verdict.title}
          </h2>
          <p className="mt-0.5 text-zinc-500">
            {several
              ? "На фото несколько игрушек из базы — для каждой своя карточка."
              : verdict.hint}
          </p>
        </div>
      </div>
      <p className="mt-4 text-xs text-zinc-400">
        {toys === 0
          ? "Игрушка не выделена — сравнивалось всё фото"
          : `На фото ${toys} ${plural(toys, TOYS)}`}{" "}
        · ответ за {formatDuration(answer.elapsed_ms)}
      </p>
      {answer.matches.length > 0 ? (
        <section aria-label="Игрушка 1" className="mt-5">
          {several ? (
            <ToyHeading
              number={1}
              verdict={answer.verdict === "found" ? "found" : "ambiguous"}
            />
          ) : null}
          <MatchList matches={answer.matches} accept={answer.accept} />
        </section>
      ) : null}
      {answer.others.map((toy, index) => (
        <section
          // biome-ignore lint/suspicious/noArrayIndexKey: toys are numbered, not identified
          key={index}
          aria-label={`Игрушка ${index + 2}`}
          className="mt-6"
        >
          <ToyHeading number={index + 2} verdict={toy.verdict} />
          <MatchList matches={toy.matches} accept={answer.accept} />
        </section>
      ))}
      {strangers > 0 ? (
        <p className="mt-6 flex items-start gap-3 rounded-2xl bg-zinc-50 p-4 text-sm text-zinc-600">
          <span className="grid size-6 shrink-0 place-items-center rounded-full bg-zinc-700 text-xs font-semibold text-white">
            ?
          </span>
          <span>
            Ещё {strangers} {plural(strangers, STRANGERS)} ни на одну карточку
            тестовой базы — скорее всего, это другие покупки. На фото{" "}
            {strangers === 1 ? "она обведена" : "они обведены"} пунктиром.
          </span>
        </p>
      ) : null}
      {answer.nearest ? (
        <div className="mt-6">
          <p className="mb-3 text-sm text-zinc-500">
            Самая похожая карточка — но сходство ниже порога{" "}
            {formatScore(answer.accept)}, поэтому это не ответ:
          </p>
          <ProductCard
            card={answer.nearest.card}
            score={answer.nearest.score}
            accept={answer.accept}
            muted
          />
        </div>
      ) : null}
    </div>
  );
}

/**
 * The answer side of the search: what to try before a search, the search running,
 * then its answer or error. One live region throughout, so each change is announced.
 */
export function AnswerPanel({
  answer,
  pending,
  error,
  onRetry,
  idle,
}: {
  answer?: SearchAnswer;
  pending: boolean;
  error?: Error | null;
  onRetry?: () => void;
  idle?: ReactNode;
}) {
  let body = idle;
  if (pending) {
    body = <Searching />;
  } else if (error) {
    body = (
      <div className="flex items-start gap-4">
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-critical/10 text-critical">
          <IconAlert className="size-5" />
        </span>
        <div>
          <h2 className="text-lg font-semibold">Поиск не удался</h2>
          <p className="mt-1 text-zinc-600">{error.message}</p>
          {onRetry ? (
            <button
              type="button"
              onClick={onRetry}
              className="mt-4 rounded-full bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-zinc-700"
            >
              Повторить
            </button>
          ) : null}
        </div>
      </div>
    );
  } else if (answer) {
    body = <Answer answer={answer} />;
  }
  return (
    <section
      aria-label="Ответ"
      aria-live="polite"
      aria-busy={pending}
      className="rounded-3xl bg-white p-6 ring-1 ring-zinc-200 sm:p-8"
    >
      {body}
    </section>
  );
}
