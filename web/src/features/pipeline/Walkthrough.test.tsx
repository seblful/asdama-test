import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { stubApi } from "../../testing/api";
import {
  makeAnswer,
  makeCard,
  makeChecked,
  makePhoto,
} from "../../testing/fixtures";
import { renderWithQueries } from "../../testing/render";
import { Walkthrough } from "./Walkthrough";

afterEach(() => {
  vi.unstubAllGlobals();
});

const RIGHT = makeCard();
const SIBLING = makeCard({ nm_id: 698029622, title: "Димогоргон" });
const FOUND = makePhoto({ id: "found", outcome: "exact" });
const ABSENT = makePhoto({
  id: "absent",
  truth: makeCard({ nm_id: 1, in_base: false }),
  sibling_in_base: true,
  outcome: "rejected",
});

function checked(chance: number | null) {
  return makeChecked({
    photo: FOUND,
    answer: makeAnswer({
      check_accept: 0.9743,
      check_margin: 0.1,
      shortlist: [
        { card: RIGHT, similarity: 0.41, chance },
        {
          card: SIBLING,
          similarity: 0.33,
          chance: chance === null ? null : 0.2,
        },
      ],
    }),
  });
}

test("walks the first example through the four steps", async () => {
  stubApi({
    "GET /api/testset": [FOUND, ABSENT],
    "POST /api/testset/found/search": checked(0.99),
  });
  renderWithQueries(<Walkthrough />);

  const compare = await screen.findByRole("region", {
    name: "Шаг 2: Ищет похожие карточки",
  });
  expect(within(compare).getAllByRole("meter")).toHaveLength(2);
  const verify = screen.getByRole("region", { name: "Шаг 3: Перепроверяет" });
  const sure = within(verify).getAllByRole("meter")[0];
  expect(sure?.getAttribute("aria-valuetext")).toBe("99%");
  expect(sure?.dataset.passes).toBe("true");
  const answer = screen.getByRole("region", { name: "Шаг 4: Отвечает" });
  expect(within(answer).getByText("Товар найден")).toBeDefined();
  expect(
    screen.getByRole("region", { name: "Проверка по отзыву" }),
  ).toBeDefined();
});

test("searches the example chosen", async () => {
  const api = stubApi({
    "GET /api/testset": [FOUND, ABSENT],
    "POST /api/testset/found/search": checked(0.99),
    "POST /api/testset/absent/search": makeChecked({
      photo: ABSENT,
      answer: makeAnswer({ verdict: "not_found", matches: [] }),
      outcome: "rejected",
    }),
  });
  renderWithQueries(<Walkthrough />);

  await userEvent.click(
    await screen.findByRole("button", { name: /Говорит, что товара нет/ }),
  );

  expect(
    await screen.findByText("Товар не найден в тестовой базе"),
  ).toBeDefined();
  expect(
    api.mock.calls.some(([url]) => String(url).endsWith("/absent/search")),
  ).toBe(true);
});

test("says so when Gemini did not check the cards", async () => {
  stubApi({
    "GET /api/testset": [FOUND],
    "POST /api/testset/found/search": checked(null),
  });
  renderWithQueries(<Walkthrough />);

  const verify = await screen.findByRole("region", {
    name: "Шаг 3: Перепроверяет",
  });
  expect(within(verify).queryByRole("meter")).toBeNull();
  expect(within(verify).getByText("Проверки не было.")).toBeDefined();
});
