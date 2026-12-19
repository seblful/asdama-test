import { type ReactNode, useState } from "react";
import type { Match } from "../../api/client";
import { formatPercent, formatScore } from "../../lib/format";
import { IconAlert, IconApprox, IconNone, IconSearch } from "../../ui/icons";
import { PhotoFrame } from "../../ui/PhotoFrame";
import { Article, WildberriesLink } from "../catalog/ProductCard";
import { VERDICTS } from "./verdicts";

/** What the card side of the comparison shows. */
export type CardSide =
  | { kind: "idle" }
  | { kind: "pending" }
  | { kind: "error"; message: string; onRetry?: () => void }
  | {
      kind: "cards";
      matches: readonly Match[];
      accept: number;
      checkAccept?: number | null;
    }
  | {
      kind: "empty";
      verdict: "not_found" | "unclear" | "no_toy";
      nearest: Match | null;
      accept: number;
      checkAccept?: number | null;
    };

/** Where a card counts as found, on the scale of its score. */
function threshold(
  match: Match,
  accept: number,
  checkAccept: number | null,
): string {
  return match.checked && checkAccept !== null
    ? formatPercent(checkAccept)
    : formatScore(accept);
}

/** Say what the score measures, and from where a card counts as found. */
function scoreTitle(
  match: Match,
  accept: number,
  checkAccept: number | null,
): string {
  const from = threshold(match, accept, checkAccept);
  return match.checked
    ? `Насколько модель Gemini уверена, что на фото этот товар; товар считается найденным от ${from}`
    : `Насколько фото похоже на карточку; товар считается найденным от ${from}`;
}

/** The score as a person reads it: Gemini's confidence, or the similarity. */
function scoreLabel(match: Match): string {
  return match.checked
    ? `уверенность ${formatPercent(match.score)}`
    : `сходство ${formatScore(match.score)}`;
}

/** A dashed frame's message: what is, or is not, there. */
function Message({
  icon,
  title,
  children,
}: {
  icon: ReactNode;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center px-6 text-center">
      {icon}
      <p className="mt-4 text-lg font-semibold text-balance">{title}</p>
      <div className="mt-1.5 text-sm text-pretty text-zinc-500">{children}</div>
    </div>
  );
}

/** The card the photo shows, or the variants it may be, one at a time. */
function Cards({
  matches,
  accept,
  checkAccept,
}: {
  matches: readonly Match[];
  accept: number;
  checkAccept: number | null;
}) {
  const [shown, setShown] = useState(0);
  const match = matches[shown] ?? matches[0];
  if (match === undefined) {
    return null;
  }
  const { card } = match;
  const several = matches.length > 1;
  return (
    <>
      <PhotoFrame>
        <a
          href={card.url}
          target="_blank"
          rel="noreferrer"
          className="block size-full"
          tabIndex={-1}
        >
          <img
            key={card.nm_id}
            src={card.photo_url}
            alt={card.title}
            className="size-full animate-rise object-cover"
          />
        </a>
        {several ? (
          <span className="absolute top-3 left-3 rounded-full bg-white/90 px-2.5 py-1 text-xs font-medium shadow-sm backdrop-blur">
            Вариант {shown + 1} из {matches.length}
          </span>
        ) : null}
      </PhotoFrame>
      <div className="space-y-2.5">
        <div>
          <p className="text-[11px] font-medium tracking-wide text-zinc-400 uppercase">
            {card.brand}
          </p>
          <h3 className="mt-0.5 text-lg leading-snug font-semibold text-balance">
            {card.title}
          </h3>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
          <Article nmId={card.nm_id} />
          <span
            title={scoreTitle(match, accept, checkAccept)}
            className="rounded-lg bg-zinc-200/70 px-2 py-0.5 text-xs whitespace-nowrap text-zinc-600 tabular-nums"
          >
            {scoreLabel(match)}
          </span>
        </div>
        <WildberriesLink card={card} />
        {several ? (
          <div className="space-y-2 pt-1">
            <div className="flex gap-2">
              {matches.map((variant, index) => (
                <button
                  key={variant.card.nm_id}
                  type="button"
                  aria-pressed={index === shown}
                  aria-label={`Вариант ${index + 1}: ${variant.card.title}`}
                  onClick={() => setShown(index)}
                  className={`overflow-hidden rounded-lg transition ${
                    index === shown
                      ? "ring-2 ring-zinc-900 ring-offset-2 ring-offset-zinc-100"
                      : "opacity-70 ring-1 ring-zinc-200 hover:opacity-100"
                  }`}
                >
                  <img
                    src={variant.card.photo_url}
                    alt=""
                    className="h-15 w-11 object-cover"
                  />
                </button>
              ))}
            </div>
            <p className="text-sm text-zinc-500">{VERDICTS.ambiguous.hint}</p>
          </div>
        ) : null}
      </div>
    </>
  );
}

/** Why no card is shown: not in the base, a toy too murky, or no toy at all. */
function NoCard({ side }: { side: Extract<CardSide, { kind: "empty" }> }) {
  const verdict = VERDICTS[side.verdict];
  const icon =
    side.verdict === "unclear" ? (
      <IconApprox className="size-7 text-zinc-400" />
    ) : (
      <IconNone className="size-7 text-zinc-400" />
    );
  const title =
    side.verdict === "not_found" ? "Такой карточки в базе нет" : verdict.title;
  return (
    <>
      <PhotoFrame dashed>
        <Message icon={icon} title={title}>
          <p>{verdict.hint}</p>
          {side.nearest ? (
            <div className="mt-5 flex items-center gap-3 rounded-2xl bg-white p-2 pr-3 text-left text-xs ring-1 ring-zinc-200">
              <img
                src={side.nearest.card.photo_url}
                alt=""
                className="h-12 w-9 shrink-0 rounded-md object-cover opacity-70"
              />
              <span>
                {side.nearest.checked
                  ? "Gemini оценила выше других"
                  : "Самая похожая"}{" "}
                — «{side.nearest.card.title}»: {scoreLabel(side.nearest)}, а
                нужно от{" "}
                {threshold(side.nearest, side.accept, side.checkAccept ?? null)}
              </span>
            </div>
          ) : null}
        </Message>
      </PhotoFrame>
      <p className="text-sm text-zinc-500">
        {side.verdict === "not_found"
          ? "Похожую чужую карточку программа не подставляет."
          : "Карточку по такому фото не выбрать — и программа не гадает."}
      </p>
    </>
  );
}

/** The frame and caption for every side but the cards. */
function Body({ side }: { side: CardSide }) {
  switch (side.kind) {
    case "cards":
      return (
        <Cards
          matches={side.matches}
          accept={side.accept}
          checkAccept={side.checkAccept ?? null}
        />
      );
    case "empty":
      return <NoCard side={side} />;
    case "pending":
      return (
        <>
          <PhotoFrame>
            <div className="absolute inset-0 animate-pulse bg-zinc-100" />
            <p className="relative text-sm text-zinc-500">
              Сравниваем с карточками базы…
            </p>
          </PhotoFrame>
          <div className="space-y-2" aria-hidden="true">
            <div className="h-3 w-1/4 animate-pulse rounded bg-zinc-200" />
            <div className="h-4 w-3/4 animate-pulse rounded bg-zinc-200" />
            <div className="h-3 w-1/2 animate-pulse rounded bg-zinc-200" />
          </div>
        </>
      );
    case "error":
      return (
        <>
          <PhotoFrame dashed>
            <Message
              icon={<IconAlert className="size-7 text-critical" />}
              title="Поиск не удался"
            >
              <p>{side.message}</p>
              {side.onRetry ? (
                <button
                  type="button"
                  onClick={side.onRetry}
                  className="mt-4 rounded-full bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-zinc-700"
                >
                  Повторить
                </button>
              ) : null}
            </Message>
          </PhotoFrame>
          <div />
        </>
      );
    default:
      return (
        <>
          <PhotoFrame dashed>
            <Message
              icon={<IconSearch className="size-7 text-zinc-400" />}
              title="Здесь появится карточка"
            >
              Точное название, артикул и ссылка на Wildberries
            </Message>
          </PhotoFrame>
          <div />
        </>
      );
  }
}

/**
 * The card side of the comparison: a heading, the card's photo framed like the
 * buyer's, and its title, article and link below; or why there is no card.
 */
export function CardColumn({
  heading,
  side,
  className = "",
}: {
  heading: ReactNode;
  side: CardSide;
  className?: string;
}) {
  return (
    <section
      aria-label="Карточка на Wildberries"
      className={`flex flex-col gap-3 ${className}`}
    >
      {heading}
      <Body side={side} />
    </section>
  );
}
