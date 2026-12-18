import type { PhotoVerdict, Verdict } from "../../api/client";
import type { Tone } from "../../ui/StatusIcon";

/** How each verdict is worded and marked, everywhere it appears. */
export const VERDICTS: Record<
  PhotoVerdict,
  { title: string; hint: string; tone: Tone }
> = {
  found: {
    title: "Товар найден",
    hint: "Точное название, артикул и ссылка — из карточки на Wildberries.",
    tone: "good",
  },
  ambiguous: {
    title: "Точный товар не определён",
    hint: "Несколько карточек похожи почти одинаково — вот самые похожие.",
    tone: "warning",
  },
  not_found: {
    title: "Товар не найден в тестовой базе",
    hint: "Ни одна карточка не похожа на фото настолько, чтобы считать её ответом.",
    tone: "neutral",
  },
  unclear: {
    title: "Игрушку не рассмотреть",
    hint: "Она в упаковке, далеко или кадр нечёткий. Сфотографируйте игрушку без упаковки и крупнее.",
    tone: "warning",
  },
  no_toy: {
    title: "Игрушек на фото не найдено",
    hint: "Детектор не увидел на фото игрушку, и всё фото не похоже ни на одну карточку.",
    tone: "neutral",
  },
};

/** How the answer about another toy of the photo is labelled. */
export const OTHER_TOY: Record<Verdict, { label: string; tone: Tone }> = {
  found: { label: "найдена", tone: "good" },
  ambiguous: { label: "точно не определена", tone: "warning" },
  not_found: { label: "не найдена", tone: "neutral" },
};
