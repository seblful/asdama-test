import { render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { makeSummary } from "../../testing/fixtures";
import { PipelineFlow } from "./PipelineFlow";

test("shows four steps in order, each naming its technique", () => {
  render(<PipelineFlow />);

  const steps = screen.getAllByRole("article");
  expect(
    steps.map((step) => within(step).getByRole("heading").textContent),
  ).toEqual([
    "Находит игрушки",
    "Ищет похожие карточки",
    "Перепроверяет",
    "Отвечает",
  ]);
  expect(screen.getByText("Gemini decision 2")).toBeDefined();
  expect(screen.queryByText(/найдено точно/)).toBeNull();
});

test("puts how well each step does beside it once the evaluation ran", () => {
  render(
    <PipelineFlow
      totals={makeSummary({
        photos_in_base: 72,
        photos_not_in_base: 72,
        exact: 54,
        rejected: 70,
        false_match: 2,
        search_false_match: 11,
      })}
    />,
  );

  const verify = screen.getAllByRole("article")[2];
  expect(verify && within(verify).getByText("15% → 3%")).toBeDefined();
  expect(screen.getByText("товаров из базы найдено точно")).toBeDefined();
});
