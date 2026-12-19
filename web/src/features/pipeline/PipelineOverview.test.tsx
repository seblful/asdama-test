import { screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { stubApi } from "../../testing/api";
import { makeSummary } from "../../testing/fixtures";
import { renderWithQueries } from "../../testing/render";
import { PipelineOverview } from "./PipelineOverview";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("measures each step, leaving the overall numbers to the accuracy page", async () => {
  stubApi({
    "GET /api/testset/summary": makeSummary({
      photos_in_base: 72,
      photos_not_in_base: 72,
      exact: 54,
      rejected: 70,
    }),
  });
  renderWithQueries(<PipelineOverview />);

  expect(
    await screen.findByText("товаров из базы найдено точно"),
  ).toBeDefined();
  expect(screen.queryByText("Находит товар из базы")).toBeNull();
});

test("shows the steps alone before the evaluation ran", async () => {
  stubApi({
    "GET /api/testset/summary": Response.json(
      { detail: "none" },
      { status: 404 },
    ),
  });
  renderWithQueries(<PipelineOverview />);

  expect(
    await screen.findByText("Четыре шага от фото до карточки"),
  ).toBeDefined();
  expect(screen.queryByText("Находит товар из базы")).toBeNull();
});
