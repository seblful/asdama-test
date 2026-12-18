import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { stubApi } from "../../testing/api";
import { makeCard, makePhoto, makeSummary } from "../../testing/fixtures";
import { renderWithRouter } from "../../testing/render";
import { EvaluationReport } from "./EvaluationReport";

afterEach(() => {
  vi.unstubAllGlobals();
});

const PHOTOS = [
  makePhoto({
    id: "a-0",
    outcome: "exact",
    truth: makeCard({ title: "демогоргон" }),
  }),
  makePhoto({
    id: "b-0",
    outcome: "missed",
    truth: makeCard({ title: "хамелеон" }),
  }),
  makePhoto({
    id: "c-0",
    outcome: "rejected",
    truth: makeCard({ title: "стела", in_base: false }),
  }),
];

test("shows the headline numbers of the evaluation", async () => {
  stubApi({
    "GET /api/testset/summary": makeSummary(),
    "GET /api/testset": PHOTOS,
  });

  renderWithRouter(<EvaluationReport />);

  expect(await screen.findByText("169")).toBeDefined();
  expect(screen.getByText("73%")).toBeDefined();
  expect(screen.getByText("86%")).toBeDefined();
});

test("shows how the hard photos went when they were labelled", async () => {
  stubApi({
    "GET /api/testset/summary": makeSummary({
      edges: {
        single: 120,
        extra_items: 0.05,
        multi: 20,
        multi_found: 0.65,
        multi_items: 1.4,
        no_toy: 27,
        no_toy_quiet: 0.81,
        no_toy_flagged: 0.3,
        no_toy_unclear: 0.46,
        toy_flagged: 0.01,
        toy_unclear: 0.02,
      },
    }),
    "GET /api/testset": PHOTOS,
  });

  renderWithRouter(<EvaluationReport />);

  expect(await screen.findByText("Сложные фото")).toBeDefined();
  expect(screen.getByText("65%")).toBeDefined();
  expect(screen.getByText("95%")).toBeDefined();
  expect(screen.getByText("81%")).toBeDefined();
  expect(screen.getByText(/на 46% из них сказано/)).toBeDefined();
});

test("picking an outcome shows only its photos, each linking to its search", async () => {
  const user = userEvent.setup();
  stubApi({
    "GET /api/testset/summary": makeSummary(),
    "GET /api/testset": PHOTOS,
  });
  renderWithRouter(<EvaluationReport />);

  await user.click(
    await screen.findByRole("button", { name: /^Не найден: 33/ }),
  );

  const links = screen.getAllByRole("link");
  expect(links).toHaveLength(1);
  expect(links[0]?.getAttribute("href")).toBe("/?photo=b-0");
  expect(
    screen
      .getByRole("button", { name: "Не найден 1" })
      .getAttribute("aria-pressed"),
  ).toBe("true");
});

test("before the evaluation runs, says how to run it", async () => {
  stubApi({
    "GET /api/testset/summary": Response.json(
      { detail: "no" },
      { status: 404 },
    ),
    "GET /api/testset": PHOTOS,
  });

  renderWithRouter(<EvaluationReport />);

  expect(await screen.findByText(/Оценка ещё не запускалась/)).toBeDefined();
});
