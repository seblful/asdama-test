import type { CheckedAnswer } from "../../api/client";
import { StatusIcon } from "../../ui/StatusIcon";
import { OUTCOMES } from "../testset/outcomes";

/** The outcome of a photo whose toy cannot be recognised, which no card is right for. */
const NO_TOY_VERDICTS = {
  quiet: "Ответ верный: игрушку на фото не узнать, и карточка не показана",
  shown: "Ошибка: игрушку на фото не узнать, но показана карточка",
} as const;

/** Where the buyer's card is relative to the base, which says what a right answer is. */
function whereTheCardIs({ photo }: CheckedAnswer): string {
  if (photo.scene === "no_toy") {
    return "но на фото её не узнать — верный ответ: ничего не показывать";
  }
  if (photo.truth.in_base) {
    return "есть в тестовой базе";
  }
  return photo.sibling_in_base
    ? "нет в тестовой базе, но там есть товары той же серии"
    : "нет в тестовой базе";
}

/** The answer to a buyer's photo, checked against the card the buyer received. */
export function TruthCheck({ checked }: { checked: CheckedAnswer }) {
  const { tone } = OUTCOMES[checked.outcome];
  const blank = checked.photo.scene === "no_toy";
  const verdict = blank
    ? NO_TOY_VERDICTS[checked.outcome === "rejected" ? "quiet" : "shown"]
    : OUTCOMES[checked.outcome].verdict;
  const truth = checked.photo.truth;
  return (
    <section
      aria-label="Проверка по отзыву"
      className="animate-rise rounded-3xl bg-white p-6 ring-1 ring-zinc-200 sm:p-8"
    >
      <p className="text-xs font-medium tracking-wide text-zinc-400 uppercase">
        Проверка по отзыву
      </p>
      <div className="mt-3 flex items-center gap-3">
        <StatusIcon tone={tone} />
        <p className="text-lg font-semibold">{verdict}</p>
      </div>
      <div className="mt-5 flex gap-4 rounded-2xl bg-zinc-50 p-3">
        <img
          src={truth.photo_url}
          alt={truth.title}
          className="h-20 w-15 shrink-0 rounded-lg bg-zinc-100 object-cover"
        />
        <div className="min-w-0 text-sm">
          <p className="text-zinc-500">Покупатель получил</p>
          <a
            href={truth.url}
            target="_blank"
            rel="noreferrer"
            className="mt-0.5 line-clamp-2 font-medium underline decoration-zinc-300 underline-offset-4 hover:decoration-zinc-900"
          >
            {truth.title}
          </a>
          <p className="mt-1 text-zinc-500">
            Артикул {truth.nm_id} · {whereTheCardIs(checked)}
          </p>
          {checked.photo.scene === "several_toys" ? (
            <p className="mt-1 text-zinc-500">
              На фото рядом есть и другие игрушки: отзыв проверяет только
              купленную, карточки остальных проверить не по чему.
            </p>
          ) : null}
        </div>
      </div>
    </section>
  );
}
