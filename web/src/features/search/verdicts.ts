import type { PhotoVerdict } from "../../api/client";
import type { PluralForms } from "../../lib/format";
import type { Tone } from "../../ui/StatusIcon";

/** How each verdict is worded and marked, everywhere it appears. */
export const VERDICTS: Record<
  PhotoVerdict,
  { title: string; short: string; hint: string; tone: Tone }
> = {
  found: {
    title: "Товар найден",
    short: "Найден",
    hint: "Точное название, артикул и ссылка — из карточки на Wildberries.",
    tone: "good",
  },
  ambiguous: {
    title: "Точный товар не определён",
    short: "Варианты",
    hint: "Карточки почти одинаково похожи на фото — сравните их сами.",
    tone: "warning",
  },
  not_found: {
    title: "Товар не найден в тестовой базе",
    short: "Нет в базе",
    hint: "Ни одна карточка не похожа на фото настолько, чтобы считать её ответом.",
    tone: "neutral",
  },
  unclear: {
    title: "Игрушку не рассмотреть",
    short: "Не рассмотреть",
    hint: "Она в упаковке, далеко или кадр нечёткий. Сфотографируйте игрушку без упаковки и крупнее.",
    tone: "warning",
  },
  no_toy: {
    title: "Игрушек на фото не найдено",
    short: "Нет игрушки",
    hint: "На фото не видно игрушки, и всё фото не похоже ни на одну карточку.",
    tone: "neutral",
  },
};

/** The plural forms of "variant", for the count of cards an ambiguous toy has. */
export const VARIANTS: PluralForms = {
  one: "вариант",
  few: "варианта",
  many: "вариантов",
};
