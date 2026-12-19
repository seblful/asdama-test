import type { EvaluationSummary } from "../../api/client";
import { formatPercent } from "../../lib/format";

/** The steps of the search, in the order a photo goes through them. */
export type StageKey = "detect" | "compare" | "verify" | "answer";

/** One step of the search in plain words, and the technique behind it. */
export interface Stage {
  key: StageKey;
  title: string;
  text: string;
  tech: string;
}

/** A number that says how well a step does its part, and what it counts. */
export interface StepMetric {
  value: string;
  label: string;
}

export const STAGES: readonly Stage[] = [
  {
    key: "detect",
    title: "Находит игрушки",
    text: "Отмечает на фото каждую игрушку: в руке, на полке, в пакете, среди других покупок.",
    tech: "Детектор YOLOE-26 s, дообученный на 1000 фото",
  },
  {
    key: "compare",
    title: "Ищет похожие карточки",
    text: "Сравнивает фото и каждую игрушку на нём с фото всех карточек базы и берёт три самые похожие.",
    tech: "SigLIP 2 so400m, дообученная на фото покупателей",
  },
  {
    key: "verify",
    title: "Перепроверяет",
    text: "Модель Gemini смотрит на фото рядом с этими тремя карточками и оценивает, насколько каждая — этот товар: замечает цвет, детали и позы.",
    tech: "Gemini decision 2",
  },
  {
    key: "answer",
    title: "Отвечает",
    text: "Уверена в одной карточке — показывает её. Не уверена — говорит «не найден», а упаковку или размытый кадр отличает от товара не из базы.",
    tech: "Пороги подобраны на отдельной части фото",
  },
];

/** Measure each step on the held-out photos, from the evaluation's totals. */
export function stageMetrics(
  totals: EvaluationSummary,
): Record<StageKey, StepMetric[]> {
  const inBase = totals.photos_in_base;
  const notInBase = totals.photos_not_in_base;
  const detect: StepMetric[] = [];
  if (totals.edges) {
    const toys = totals.edges.single + totals.edges.multi;
    detect.push({
      value: formatPercent(1 - totals.edges.toy_flagged),
      label: `фото с игрушкой, где она замечена (из ${toys})`,
    });
  }
  const verify: StepMetric[] = [];
  if (totals.search_false_match != null) {
    const before = formatPercent(totals.search_false_match / notInBase);
    const after = formatPercent(totals.false_match / notInBase);
    verify.push({
      value: `${before} → ${after}`,
      label: "чужих карточек на товарах не из базы: без проверки и с ней",
    });
  }
  return {
    detect,
    compare: [
      {
        value: formatPercent(totals.top3),
        label: `верная карточка среди трёх самых похожих (из ${inBase} фото)`,
      },
    ],
    verify,
    answer: [
      {
        value: formatPercent(totals.exact / inBase),
        label: "товаров из базы найдено точно",
      },
      {
        value: formatPercent(totals.rejected / notInBase),
        label: "товаров не из базы — верно «не найден»",
      },
    ],
  };
}
