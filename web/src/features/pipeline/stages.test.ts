import { expect, test } from "vitest";
import { makeSummary } from "../../testing/fixtures";
import { STAGES, stageMetrics } from "./stages";

const EDGES = {
  single: 138,
  extra_items: 0,
  multi: 43,
  multi_found: 0.26,
  multi_items: 0.26,
  no_toy: 42,
  no_toy_quiet: 0.9,
  no_toy_flagged: 0.17,
  no_toy_unclear: 0.55,
  toy_flagged: 0,
  toy_unclear: 0.02,
};

test("measures each step on the held-out photos", () => {
  const metrics = stageMetrics(
    makeSummary({
      photos_in_base: 72,
      photos_not_in_base: 72,
      exact: 54,
      rejected: 70,
      false_match: 2,
      search_false_match: 11,
      top3: 0.958,
      edges: EDGES,
    }),
  );

  expect(metrics.detect).toEqual([
    { value: "100%", label: "фото с игрушкой, где она замечена (из 181)" },
  ]);
  expect(metrics.compare[0]?.value).toBe("96%");
  expect(metrics.verify[0]?.value).toBe("15% → 3%");
  expect(metrics.answer.map((metric) => metric.value)).toEqual(["75%", "97%"]);
});

test("leaves out what the evaluation did not measure", () => {
  const metrics = stageMetrics(makeSummary({ edges: null }));

  expect(metrics.detect).toEqual([]);
  expect(metrics.verify).toEqual([]);
});

test("names the four steps in the order a photo goes through them", () => {
  expect(STAGES.map((stage) => stage.key)).toEqual([
    "detect",
    "compare",
    "verify",
    "answer",
  ]);
});
