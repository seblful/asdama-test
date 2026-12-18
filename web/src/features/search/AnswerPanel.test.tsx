import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { makeAnswer, makeCard } from "../../testing/fixtures";
import { AnswerPanel } from "./AnswerPanel";

test("before a search, shows what to try in the answer's place", () => {
  render(<AnswerPanel pending={false} idle={<p>Посмотрите на примерах</p>} />);

  expect(screen.getByRole("region", { name: "Ответ" }).textContent).toContain(
    "Посмотрите на примерах",
  );
});

test("a search replaces what to try", () => {
  render(<AnswerPanel pending idle={<p>Посмотрите на примерах</p>} />);

  expect(screen.queryByText("Посмотрите на примерах")).toBeNull();
});

test("a found toy shows its one card", () => {
  render(<AnswerPanel pending={false} answer={makeAnswer()} />);

  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe(
    "Товар найден",
  );
  expect(screen.getAllByRole("article")).toHaveLength(1);
  expect(screen.getByText(/На фото 1 игрушка · ответ за 420 мс/)).toBeDefined();
  expect(screen.getByText("сходство 0,170").getAttribute("title")).toContain(
    "от 0,156",
  );
});

test("an ambiguous answer shows up to three ranked variants", () => {
  const matches = [1, 2, 3].map((nm) => ({
    card: makeCard({ nm_id: nm }),
    score: 0.2,
  }));

  render(
    <AnswerPanel
      pending={false}
      answer={makeAnswer({ verdict: "ambiguous", matches })}
    />,
  );

  expect(screen.getByText("Точный товар не определён")).toBeDefined();
  expect(screen.getAllByRole("article")).toHaveLength(3);
  expect(screen.getByText(/Вариант 3/)).toBeDefined();
});

test("not found shows no answer, only the nearest card, marked as below the bar", () => {
  const answer = makeAnswer({
    verdict: "not_found",
    matches: [],
    nearest: { card: makeCard(), score: 0.02 },
    boxes: [],
  });

  render(<AnswerPanel pending={false} answer={answer} />);

  expect(screen.getByText("Товар не найден в тестовой базе")).toBeDefined();
  expect(screen.getByText(/сходство ниже порога 0,156/)).toBeDefined();
  expect(screen.getByText(/сравнивалось всё фото/)).toBeDefined();
});

test("a failed search explains itself and can be retried", async () => {
  const onRetry = vi.fn();
  render(
    <AnswerPanel
      pending={false}
      error={new Error("Сервер не отвечает")}
      onRetry={onRetry}
    />,
  );

  await userEvent.click(screen.getByRole("button", { name: "Повторить" }));

  expect(screen.getByText("Сервер не отвечает")).toBeDefined();
  expect(onRetry).toHaveBeenCalledOnce();
});

test("while searching, says what it is doing", () => {
  render(<AnswerPanel pending answer={makeAnswer()} />);

  expect(
    screen.getByRole("progressbar", { name: "Ищем игрушку" }),
  ).toBeDefined();
  expect(screen.queryByText("Товар найден")).toBeNull();
});

test("several toys of the base get a numbered card each", () => {
  const answer = makeAnswer({
    others: [
      {
        verdict: "ambiguous",
        matches: [2, 3].map((nm) => ({
          card: makeCard({ nm_id: nm, title: `фигурка ${nm}` }),
          score: 0.15,
        })),
        box: { left: 0.5, top: 0, width: 0.5, height: 1 },
      },
    ],
    unmatched: [{ left: 0.8, top: 0.8, width: 0.2, height: 0.2 }],
  });

  render(<AnswerPanel pending={false} answer={answer} />);

  expect(screen.getByText(/для каждой своя карточка/)).toBeDefined();
  expect(screen.getByText("Игрушка 1 — найдена")).toBeDefined();
  expect(screen.getByText("Игрушка 2 — точно не определена")).toBeDefined();
  expect(screen.getAllByRole("article")).toHaveLength(3);
  expect(
    screen.getByText(/Ещё 1 игрушка не похожа ни на одну карточку/),
  ).toBeDefined();
  expect(screen.getByText(/На фото 3 игрушки/)).toBeDefined();
});

test("a toy too murky to make out asks for another photo", () => {
  const answer = makeAnswer({ verdict: "unclear", matches: [] });

  render(<AnswerPanel pending={false} answer={answer} />);

  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe(
    "Игрушку не рассмотреть",
  );
  expect(screen.getByText(/без упаковки и крупнее/)).toBeDefined();
  expect(screen.queryAllByRole("article")).toHaveLength(0);
});

test("a photo without a toy says so and shows no card", () => {
  const answer = makeAnswer({
    verdict: "no_toy",
    matches: [],
    box: null,
    boxes: [],
  });

  render(<AnswerPanel pending={false} answer={answer} />);

  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe(
    "Игрушек на фото не найдено",
  );
  expect(screen.queryAllByRole("article")).toHaveLength(0);
});
