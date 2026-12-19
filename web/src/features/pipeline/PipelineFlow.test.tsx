import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { stubApi } from "../../testing/api";
import { makeChecked, makePhoto, makeSummary } from "../../testing/fixtures";
import { renderWithQueries } from "../../testing/render";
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

afterEach(() => {
  vi.unstubAllGlobals();
});

test("a step clicked shows it on a buyer's photo, and clicked again hides it", async () => {
  const photo = makePhoto({ id: "found", outcome: "exact" });
  stubApi({
    "GET /api/testset": [photo],
    "POST /api/testset/found/search": makeChecked({ photo }),
  });
  renderWithQueries(<PipelineFlow />);
  const step = screen.getByRole("button", {
    name: "Шаг 1: Находит игрушки — показать на фото",
  });

  await userEvent.click(step);
  expect(step.getAttribute("aria-expanded")).toBe("true");
  expect(
    await screen.findByRole("region", { name: "Пример: Находит игрушки" }),
  ).toBeDefined();
  expect(await screen.findByText(/Игрушек на фото: 1/)).toBeDefined();

  await userEvent.click(step);
  expect(
    screen.queryByRole("region", { name: "Пример: Находит игрушки" }),
  ).toBeNull();
});
