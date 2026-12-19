import type { CheckedAnswer } from "../../api/client";
import { StatusIcon } from "../../ui/StatusIcon";
import { OUTCOMES } from "../testset/outcomes";

/** The outcome of a photo whose toy cannot be recognised, which no card is right for. */
const NO_TOY_VERDICTS = {
  quiet: "Ответ верный: игрушку на фото не узнать, и карточка не показана",
  own: "Ответ верный: игрушку на фото трудно узнать, но показана карточка покупателя",
  shown: "Ошибка: игрушку на фото не узнать, но показана карточка",
} as const;

/** Which no-toy verdict an outcome is: nothing shown, the buyer's card, or another. */
function noToyVerdict(outcome: CheckedAnswer["outcome"]): string {
  if (outcome === "rejected") {
    return NO_TOY_VERDICTS.quiet;
  }
  return outcome === "exact" ? NO_TOY_VERDICTS.own : NO_TOY_VERDICTS.shown;
}

/** Where the buyer's card is relative to the base, which says what a right answer is. */
function whereTheCardIs({ photo }: CheckedAnswer): string {
  if (photo.scene === "no_toy") {
    return "на фото её трудно узнать — верно ничего не показывать или показать её";
  }
  if (photo.truth.in_base) {
    return "есть в тестовой базе";
  }
  if (photo.same_as) {
    return `в тестовой базе тот же товар — «${photo.same_as.title}»`;
  }
  return photo.sibling_in_base
    ? "нет в тестовой базе, но там есть товары той же серии"
    : "нет в тестовой базе";
}

/**
 * The answer to a buyer's photo, checked against the card the buyer received: a
 * bar under the comparison, with the verdict on the left and the card on the right.
 */
export function TruthCheck({ checked }: { checked: CheckedAnswer }) {
  const { tone } = OUTCOMES[checked.outcome];
  const blank = checked.photo.scene === "no_toy";
  const verdict = blank
    ? noToyVerdict(checked.outcome)
    : OUTCOMES[checked.outcome].verdict;
  const truth = checked.photo.truth;
  return (
    <section
      aria-label="Проверка по отзыву"
      className="animate-rise flex flex-col gap-4 rounded-3xl bg-white p-4 ring-1 ring-zinc-200 sm:flex-row sm:items-center sm:p-5"
    >
      <div className="flex min-w-0 flex-1 items-start gap-3">
        <StatusIcon tone={tone} />
        <div className="min-w-0">
          <p className="text-xs font-medium tracking-wide text-zinc-400 uppercase">
            Проверка по отзыву
          </p>
          <p className="mt-0.5 font-semibold text-pretty">{verdict}</p>
          {checked.photo.scene === "several_toys" ? (
            <p className="mt-1 text-sm text-zinc-500">
              На фото рядом есть и другие игрушки: отзыв проверяет только
              купленную, карточки остальных проверить не по чему.
            </p>
          ) : null}
        </div>
      </div>
      <div className="flex min-w-0 items-center gap-3 rounded-2xl bg-zinc-50 p-2 pr-4 sm:max-w-[55%]">
        <img
          src={truth.photo_url}
          alt={truth.title}
          className="h-16 w-12 shrink-0 rounded-lg bg-zinc-100 object-cover"
        />
        <div className="min-w-0 text-sm">
          <p className="text-zinc-500">Покупатель получил</p>
          <a
            href={truth.url}
            target="_blank"
            rel="noreferrer"
            className="mt-0.5 line-clamp-1 font-medium underline decoration-zinc-300 underline-offset-4 hover:decoration-zinc-900"
          >
            {truth.title}
          </a>
          <p className="mt-0.5 text-zinc-500">
            Артикул {truth.nm_id} · {whereTheCardIs(checked)}
          </p>
        </div>
      </div>
    </section>
  );
}
