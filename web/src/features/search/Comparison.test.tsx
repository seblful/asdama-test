import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { makeAnswer, makeCard } from "../../testing/fixtures";
import { Comparison, type Subject } from "./Comparison";

const SUBJECT: Subject = {
  src: "blob:x",
  alt: "Фото покупателя",
  label: "Фото покупателя",
};

/** Render a comparison that has settled on an answer. */
function answered(answer = makeAnswer()) {
  return render(
    <Comparison
      subject={SUBJECT}
      answer={answer}
      pending={false}
      onFile={vi.fn()}
    />,
  );
}

test("before a search, the photo frame takes a photo and the card frame waits", () => {
  render(<Comparison pending={false} onFile={vi.fn()} />);

  expect(screen.getByText("Перетащите фото игрушки")).toBeDefined();
  expect(screen.getByText("Здесь появится карточка")).toBeDefined();
  expect(screen.queryByRole("heading", { level: 2 })).toBeNull();
  // On a phone the empty card frame waits off screen until there is a card.
  expect(
    screen.getByRole("region", { name: "Карточка на Wildberries" }).className,
  ).toContain("max-lg:hidden");
});

test("a found toy stands beside its card, the verdict on the seam", () => {
  answered();

  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe(
    "Товар найден",
  );
  expect(
    screen.getByText("Найден", { selector: "[role=status]" }),
  ).toBeDefined();
  expect(screen.getByRole("heading", { level: 3 }).textContent).toBe(
    "очень странные дела демогоргон игрушка",
  );
  expect(screen.getByText("сходство 0,170").getAttribute("title")).toContain(
    "от 0,156",
  );
  expect(screen.getByText("1 игрушка · ответ за 420 мс")).toBeDefined();
});

test("an ambiguous toy shows its variants one at a time", async () => {
  const matches = [1, 2, 3].map((nm) => ({
    card: makeCard({ nm_id: nm, title: `фигурка ${nm}` }),
    score: 0.2,
  }));
  answered(makeAnswer({ verdict: "ambiguous", matches }));

  expect(
    screen.getByText("3 варианта", { selector: "[role=status]" }),
  ).toBeDefined();
  expect(screen.getByText("Вариант 1 из 3")).toBeDefined();
  await userEvent.click(
    screen.getByRole("button", { name: "Вариант 2: фигурка 2" }),
  );

  expect(screen.getByRole("heading", { level: 3 }).textContent).toBe(
    "фигурка 2",
  );
  expect(screen.getByText("Вариант 2 из 3")).toBeDefined();
});

test("not found says so, and the nearest card falls short of the bar", () => {
  answered(
    makeAnswer({
      verdict: "not_found",
      matches: [],
      boxes: [],
      nearest: { card: makeCard({ title: "мяу гатито" }), score: 0.02 },
    }),
  );

  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe(
    "Товар не найден в тестовой базе",
  );
  expect(screen.getByText("Такой карточки в базе нет")).toBeDefined();
  expect(
    screen.getByText(/«мяу гатито»: сходство 0,020, а нужно от 0,156/),
  ).toBeDefined();
  expect(screen.getByText(/Игрушка не выделена/)).toBeDefined();
});

test("a toy too murky to make out asks for another photo", () => {
  answered(makeAnswer({ verdict: "unclear", matches: [] }));

  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe(
    "Игрушку не рассмотреть",
  );
  expect(screen.getByText(/без упаковки и крупнее/)).toBeDefined();
  expect(screen.queryByRole("heading", { level: 3 })).toBeNull();
});

test("a photo without a toy says so and shows no card", () => {
  answered(
    makeAnswer({ verdict: "no_toy", matches: [], box: null, boxes: [] }),
  );

  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe(
    "Игрушек на фото не найдено",
  );
  expect(screen.queryByRole("heading", { level: 3 })).toBeNull();
});

test("with several toys, a tab or a box picks whose card is shown", async () => {
  const user = userEvent.setup();
  answered(
    makeAnswer({
      others: [
        {
          verdict: "found",
          matches: [
            { card: makeCard({ nm_id: 2, title: "хамелеон" }), score: 0.3 },
          ],
          box: { left: 0.5, top: 0, width: 0.5, height: 1 },
        },
      ],
      unmatched: [{ left: 0.8, top: 0.8, width: 0.2, height: 0.2 }],
    }),
  );

  await user.click(screen.getByRole("button", { name: "Игрушка 2" }));
  expect(screen.getByRole("heading", { level: 3 }).textContent).toBe(
    "хамелеон",
  );
  await user.click(
    screen.getByRole("button", { name: "Показать карточку игрушки 1" }),
  );
  expect(screen.getByRole("heading", { level: 3 }).textContent).toBe(
    "очень странные дела демогоргон игрушка",
  );
  expect(screen.getByText(/3 игрушки · ответ за/)).toBeDefined();
  expect(
    screen.getByText(/Ещё 1 игрушка не похожа ни на одну карточку — обведена/),
  ).toBeDefined();
});

test("a failed search explains itself and can be retried", async () => {
  const onRetry = vi.fn();
  render(
    <Comparison
      subject={SUBJECT}
      pending={false}
      error={new Error("Сервер не отвечает")}
      onRetry={onRetry}
      onFile={vi.fn()}
    />,
  );

  await userEvent.click(screen.getByRole("button", { name: "Повторить" }));

  expect(screen.getByText("Сервер не отвечает")).toBeDefined();
  expect(
    screen.getByText("Ошибка", { selector: "[role=status]" }),
  ).toBeDefined();
  expect(onRetry).toHaveBeenCalledOnce();
});

test("while searching, shows it is at work and no stale answer", () => {
  render(
    <Comparison
      subject={SUBJECT}
      answer={makeAnswer()}
      pending
      onFile={vi.fn()}
    />,
  );

  expect(
    screen.getByRole("progressbar", { name: "Ищем игрушку" }),
  ).toBeDefined();
  expect(screen.queryByText("Товар найден")).toBeNull();
});
