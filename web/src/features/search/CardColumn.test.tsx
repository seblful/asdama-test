import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { makeCard } from "../../testing/fixtures";
import { CardColumn } from "./CardColumn";

const HEADING = <p>Карточка на Wildberries</p>;

test("one card: its photo, title, article and link", () => {
  const card = makeCard();
  render(
    <CardColumn
      heading={HEADING}
      side={{ kind: "cards", matches: [{ card, score: 0.5 }], accept: 0.42 }}
    />,
  );

  expect(screen.getByRole("img", { name: card.title })).toBeDefined();
  expect(screen.getByRole("heading", { level: 3 }).textContent).toBe(
    card.title,
  );
  expect(screen.getByText(String(card.nm_id))).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Открыть на Wildberries" })
      .getAttribute("href"),
  ).toBe(card.url);
  expect(screen.queryByText(/Вариант/)).toBeNull();
});

test("variants switch with their thumbnails", async () => {
  const matches = [1, 2].map((nm) => ({
    card: makeCard({ nm_id: nm, title: `фигурка ${nm}` }),
    score: 0.3,
  }));
  render(
    <CardColumn
      heading={HEADING}
      side={{ kind: "cards", matches, accept: 0.42 }}
    />,
  );

  const second = screen.getByRole("button", { name: "Вариант 2: фигурка 2" });
  await userEvent.click(second);

  expect(second.getAttribute("aria-pressed")).toBe("true");
  expect(screen.getByRole("heading", { level: 3 }).textContent).toBe(
    "фигурка 2",
  );
});

test("no card in the base: why, and the card that came nearest", () => {
  render(
    <CardColumn
      heading={HEADING}
      side={{
        kind: "empty",
        verdict: "not_found",
        nearest: { card: makeCard({ title: "мяу" }), score: 0.015 },
        accept: 0.4237,
      }}
    />,
  );

  expect(screen.getByText("Такой карточки в базе нет")).toBeDefined();
  expect(screen.getByText(/сходство 0,015, а нужно от 0,424/)).toBeDefined();
  expect(screen.getByText(/не подставляет/)).toBeDefined();
});

test("an error offers to try again", async () => {
  const onRetry = vi.fn();
  render(
    <CardColumn
      heading={HEADING}
      side={{ kind: "error", message: "HTTP 500", onRetry }}
    />,
  );

  await userEvent.click(screen.getByRole("button", { name: "Повторить" }));

  expect(onRetry).toHaveBeenCalledOnce();
});

test("before a search, it says what will appear", () => {
  render(<CardColumn heading={HEADING} side={{ kind: "idle" }} />);

  expect(screen.getByText("Здесь появится карточка")).toBeDefined();
});

test("a card Gemini checked shows its confidence, not a similarity", () => {
  const card = makeCard();
  render(
    <CardColumn
      heading={HEADING}
      side={{
        kind: "cards",
        matches: [{ card, score: 0.97, checked: true }],
        accept: 0.42,
        checkAccept: 0.899,
      }}
    />,
  );

  const badge = screen.getByText("уверенность 97%");
  expect(badge.getAttribute("title")).toContain("модель Gemini");
  expect(badge.getAttribute("title")).toContain("от 90%");
});

test("a checked nearest card says how sure Gemini was, and how sure it must be", () => {
  render(
    <CardColumn
      heading={HEADING}
      side={{
        kind: "empty",
        verdict: "not_found",
        nearest: {
          card: makeCard({ title: "мяу" }),
          score: 0.3,
          checked: true,
        },
        accept: 0.4237,
        checkAccept: 0.899,
      }}
    />,
  );

  expect(screen.getByText(/уверенность 30%, а нужно от 90%/)).toBeDefined();
});
