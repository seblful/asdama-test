import { screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { stubApi } from "../../testing/api";
import {
  makeAnswer,
  makeCard,
  makeChecked,
  makePhoto,
} from "../../testing/fixtures";
import { renderWithQueries } from "../../testing/render";
import { StageExample } from "./StageExample";
import { STAGES, type StageKey } from "./stages";

afterEach(() => {
  vi.unstubAllGlobals();
});

const FOUND = makePhoto({ id: "found", outcome: "exact" });
const SIBLING = makeCard({ nm_id: 698029622, title: "Димогоргон" });

function checked(chance: number | null) {
  return makeChecked({
    photo: FOUND,
    answer: makeAnswer({
      check_accept: 0.9743,
      check_margin: 0.1,
      shortlist: [
        { card: makeCard(), similarity: 0.41, chance },
        {
          card: SIBLING,
          similarity: 0.33,
          chance: chance === null ? null : 0.2,
        },
      ],
    }),
  });
}

function show(key: StageKey, chance: number | null = 0.99) {
  stubApi({
    "GET /api/testset": [FOUND],
    "POST /api/testset/found/search": checked(chance),
  });
  const stage = STAGES.find((candidate) => candidate.key === key);
  if (!stage) {
    throw new Error(`no stage ${key}`);
  }
  renderWithQueries(<StageExample stage={stage} id="example" />);
}

test("the search step shows the similarity of each card it picked", async () => {
  show("compare");

  const example = await screen.findByRole("region", {
    name: "Пример: Ищет похожие карточки",
  });
  await within(example).findAllByRole("meter");
  expect(within(example).getAllByRole("meter")).toHaveLength(2);
  expect(
    within(example).getByRole("img", { name: "Фото покупателя из отзыва" }),
  ).toBeDefined();
});

test("the check step shows how sure Gemini is of each card", async () => {
  show("verify");

  const meters = await screen.findAllByRole("meter");
  expect(meters[0]?.getAttribute("aria-valuetext")).toBe("99%");
  expect(meters[0]?.dataset.passes).toBe("true");
});

test("the check step says so when Gemini did not answer", async () => {
  show("verify", null);

  expect(
    await screen.findByText(
      "Gemini не ответила, поэтому решает сходство из шага 2.",
    ),
  ).toBeDefined();
  expect(screen.queryByRole("meter")).toBeNull();
});

test("the answer step shows the verdict, checked against the review", async () => {
  show("answer");

  expect(await screen.findByText("Товар найден")).toBeDefined();
  expect(
    screen.getByRole("region", { name: "Проверка по отзыву" }),
  ).toBeDefined();
});
