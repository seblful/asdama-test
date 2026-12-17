import type { Verdict } from "../../api/client";
import type { Tone } from "../../ui/StatusIcon";

/** How each verdict is worded and marked, everywhere it appears. */
export const VERDICTS: Record<
  Verdict,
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
};

/** The verdicts in the order the task lists them. */
export const VERDICT_ORDER: readonly Verdict[] = [
  "found",
  "ambiguous",
  "not_found",
];
