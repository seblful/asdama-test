import type { PhotoVerdict, Verdict } from "../../api/client";
import type { Tone } from "../../ui/StatusIcon";

/** How each verdict is worded and marked, everywhere it appears. */
export const VERDICTS: Record<
  PhotoVerdict,
  { title: string; hint: string; rule: string; tone: Tone }
> = {
  found: {
    title: "Товар найден",
    hint: "Карточка из тестовой базы — название, артикул и ссылка взяты из неё.",
    rule: "Показывает точное название из карточки Wildberries, артикул, ссылку и фото.",
    tone: "good",
  },
  ambiguous: {
    title: "Точный товар не определён",
    hint: "Подходят несколько карточек — вот самые похожие.",
    rule: "Если подходят несколько карточек, показывает до трёх.",
    tone: "warning",
  },
  not_found: {
    title: "Товар не найден в тестовой базе",
    hint: "Ни одна карточка не похожа на фото настолько, чтобы считать её ответом.",
    rule: "Если подходящей карточки нет, так и сообщает.",
    tone: "neutral",
  },
  unclear: {
    title: "Игрушку не рассмотреть",
    hint: "Она в упаковке, далеко или кадр нечёткий. Сфотографируйте игрушку без упаковки и крупнее.",
    rule: "Если игрушка в пакете, в коробке или кадр размыт, просит переснять.",
    tone: "warning",
  },
  no_toy: {
    title: "Игрушек на фото не найдено",
    hint: "Детектор не увидел на фото игрушку, и всё фото не похоже ни на одну карточку.",
    rule: "Если на фото нет игрушки, говорит об этом.",
    tone: "neutral",
  },
};

/** The verdicts in the order the task lists them, then the ones it leaves implicit. */
export const VERDICT_ORDER: readonly PhotoVerdict[] = [
  "found",
  "ambiguous",
  "not_found",
  "unclear",
  "no_toy",
];

/** The rule for photos of several toys, which the verdicts alone do not show. */
export const SEVERAL_TOYS = {
  title: "На фото несколько игрушек",
  rule: "Ищет карточку для каждой игрушки отдельно; игрушки не из базы отмечает.",
} as const;

/** How the answer about another toy of the photo is labelled. */
export const OTHER_TOY: Record<Verdict, { label: string; tone: Tone }> = {
  found: { label: "найдена", tone: "good" },
  ambiguous: { label: "точно не определена", tone: "warning" },
  not_found: { label: "не найдена", tone: "neutral" },
};
