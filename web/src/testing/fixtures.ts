import type {
  CatalogCard,
  CheckedAnswer,
  EvaluationSummary,
  ReviewPhoto,
  SearchAnswer,
} from "../api/client";

/** A base card, as `GET /api/cards` returns it. */
export function makeCard(overrides: Partial<CatalogCard> = {}): CatalogCard {
  const nmId = overrides.nm_id ?? 578485649;
  return {
    nm_id: nmId,
    imt_id: 1,
    title: "очень странные дела демогоргон игрушка",
    brand: "ОСД ASDAMA",
    subject: "Фигурки и статуэтки",
    url: `https://www.wildberries.ru/catalog/${nmId}/detail.aspx`,
    photo_url: `/api/cards/${nmId}/photo`,
    in_base: true,
    ...overrides,
  };
}

/** An answer that found one card. */
export function makeAnswer(
  overrides: Partial<SearchAnswer> = {},
): SearchAnswer {
  return {
    verdict: "found",
    matches: [{ card: makeCard(), score: 0.17 }],
    box: { left: 0.1, top: 0.2, width: 0.5, height: 0.6 },
    nearest: null,
    others: [],
    unmatched: [],
    boxes: [{ left: 0.1, top: 0.2, width: 0.5, height: 0.6 }],
    accept: 0.1564,
    margin: 0.1,
    elapsed_ms: 420,
    ...overrides,
  };
}

/** A held-out review photo of a base card. */
export function makePhoto(overrides: Partial<ReviewPhoto> = {}): ReviewPhoto {
  const id = overrides.id ?? "tl7zHRj1C2pqWzFCVosL-1";
  return {
    id,
    image_url: `/api/testset/${id}/image`,
    truth: makeCard(),
    sibling_in_base: false,
    same_as: null,
    scene: "one_toy",
    packaged: false,
    outcome: "exact",
    toys: 1,
    ...overrides,
  };
}

/** A held-out photo's answer, judged exact. */
export function makeChecked(
  overrides: Partial<CheckedAnswer> = {},
): CheckedAnswer {
  return {
    photo: makePhoto(),
    answer: makeAnswer(),
    outcome: "exact",
    ...overrides,
  };
}

/** The evaluation totals reported in the README. */
export function makeSummary(
  overrides: Partial<EvaluationSummary> = {},
): EvaluationSummary {
  return {
    photos_in_base: 78,
    photos_not_in_base: 91,
    exact: 42,
    ambiguous_hit: 2,
    wrong: 1,
    missed: 33,
    rejected: 79,
    false_match: 12,
    top1: 0.7308,
    top3: 0.859,
    accept: 0.1564,
    margin: 0.1,
    score: 0.7097,
    edges: null,
    ...overrides,
  };
}
