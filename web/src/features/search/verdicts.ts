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
  // Said when the detector boxed nothing, which a toy filling the frame or seen
  // too close gets as well as a photo with no toy: so no claim that none is there.
  no_toy: {
    title: "Игрушку на фото не найти",
    short: "Не найти",
    hint: "Программа не выделила на фото игрушку, а фото целиком не похоже ни на одну карточку. Сфотографируйте игрушку целиком.",
    tone: "neutral",
  },
};

/** The plural forms of "variant", for the count of cards an ambiguous toy has. */
export const VARIANTS: PluralForms = {
  one: "вариант",
  few: "варианта",
  many: "вариантов",
};
