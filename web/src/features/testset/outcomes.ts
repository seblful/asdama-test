import type { Outcome } from "../../api/client";
import type { Tone } from "../../ui/StatusIcon";

/** How each judged outcome is named and marked, in the report and beside an answer. */
export const OUTCOMES: Record<
  Outcome,
  { label: string; verdict: string; tone: Tone }
> = {
  exact: {
    label: "Найден точно",
    verdict: "Ответ верный: это товар покупателя",
    tone: "good",
  },
  ambiguous_hit: {
    label: "Среди вариантов",
    verdict: "Почти верно: товар покупателя среди вариантов",
    tone: "warning",
  },
  wrong: {
    label: "Чужая карточка",
    verdict: "Ошибка: показана другая карточка",
    tone: "critical",
  },
  missed: {
    label: "Не найден",
    verdict: "Пропуск: товар есть в базе, но не найден",
    tone: "serious",
  },
  rejected: {
    label: "Верно: нет в базе",
    verdict: "Ответ верный: этого товара нет в базе",
    tone: "good",
  },
  false_match: {
    label: "Ложное совпадение",
    verdict: "Ошибка: товара нет в базе, но показана карточка",
    tone: "critical",
  },
};

/** Outcomes of photos whose card is in the base: it should be found. */
export const IN_BASE: readonly Outcome[] = [
  "exact",
  "ambiguous_hit",
  "wrong",
  "missed",
];

/** Outcomes of photos whose card is not in the base: it should be rejected. */
export const NOT_IN_BASE: readonly Outcome[] = ["rejected", "false_match"];
