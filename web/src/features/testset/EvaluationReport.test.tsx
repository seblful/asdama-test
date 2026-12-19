import { screen, within } from "@testing-library/react";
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

test("leads with found, refused and wrong, then what the caution costs", async () => {
  stubApi({
    "GET /api/testset/summary": makeSummary(),
    "GET /api/testset": PHOTOS,
  });

  renderWithRouter(<EvaluationReport />);

  const headline = within(
    await screen.findByRole("region", { name: "Главное" }),
  );
  expect(headline.getByText("54%")).toBeDefined();
  expect(
    headline.getByText("42 из 78 фото; ещё 2 — среди вариантов"),
  ).toBeDefined();
  expect(headline.getByText("87%")).toBeDefined();
  expect(headline.getByText("8%")).toBeDefined();
  expect(headline.getByText("13 из 169 фото")).toBeDefined();
  expect(
    headline.getByText(/42% фото товаров из базы она не узнаёт/),
  ).toBeDefined();
});

test("keeps the ranking and the thresholds for specialists, folded", async () => {
  stubApi({
    "GET /api/testset/summary": makeSummary(),
    "GET /api/testset": PHOTOS,
  });

  renderWithRouter(<EvaluationReport />);

  const details = (await screen.findByText("Подробнее для специалистов"))
    .parentElement;
  expect(details?.tagName).toBe("DETAILS");
  expect(details?.hasAttribute("open")).toBe(false);
  expect(details?.textContent).toContain("первая в списке — 73%");
  expect(details?.textContent).toContain("первых трёх — 86%");
  expect(details?.textContent).toContain("от сходства 0,156");
});

test("shows the first rows of answers, and all of them on request", async () => {
  const many = Array.from({ length: 40 }, (_, i) =>
    makePhoto({ id: `m-${i}`, outcome: "exact" }),
  );
  stubApi({
    "GET /api/testset/summary": makeSummary(),
    "GET /api/testset": many,
  });
  renderWithRouter(<EvaluationReport />);

  await userEvent.click(
    await screen.findByRole("button", { name: "Показать все 40" }),
  );

  expect(screen.getAllByRole("link")).toHaveLength(40);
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

test("says that Gemini checks the best cards, and what the check is worth", async () => {
  stubApi({
    "GET /api/testset/summary": makeSummary({
      checker: "google-decisions:gemini-decision-2:abc",
      check_accept: 0.899,
      check_margin: 0.1,
      search_score: 0.823,
      score: 0.889,
    }),
    "GET /api/testset": PHOTOS,
  });

  renderWithRouter(<EvaluationReport />);

  const headline = within(
    await screen.findByRole("region", { name: "Главное" }),
  );
  expect(
    headline.getByText(
      /С перепроверкой Gemini сбалансированная оценка — 0,889, без неё — 0,823\./,
    ),
  ).toBeDefined();
  expect(
    headline.getByRole("link", { name: "на странице «Как работает»" }),
  ).toBeDefined();
  const details = screen.getByText("Подробнее для специалистов").parentElement;
  expect(details?.textContent).toContain("не меньше чем на 90%");
  expect(details?.textContent).toContain("10 процентных пунктов");
});
