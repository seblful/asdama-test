import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { makeCard } from "../../testing/fixtures";
import { ProductCard } from "./ProductCard";

test("shows the card's exact title, article, link and photo", () => {
  const card = makeCard();
  render(<ProductCard card={card} score={0.17} />);

  expect(screen.getByRole("heading").textContent).toBe(card.title);
  expect(screen.getByText(String(card.nm_id))).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Открыть на Wildberries" })
      .getAttribute("href"),
  ).toBe(card.url);
  expect(screen.getByRole("img").getAttribute("src")).toBe(card.photo_url);
  expect(screen.getByText("сходство 0,170")).toBeDefined();
});

test("the similarity says from where a card counts as found", () => {
  render(<ProductCard card={makeCard()} score={0.17} accept={0.4237} />);

  expect(screen.getByText("сходство 0,170").getAttribute("title")).toBe(
    "Насколько фото похоже на карточку; товар считается найденным от 0,424",
  );
});

test("a ranked row says which variant it is", () => {
  render(<ProductCard card={makeCard()} rank={2} />);

  expect(screen.getByText(/Вариант 2/)).toBeDefined();
});

test("a tile links to Wildberries too", () => {
  const card = makeCard();
  render(<ProductCard card={card} layout="tile" />);

  expect(
    screen.getByRole("link", { name: "Wildberries" }).getAttribute("href"),
  ).toBe(card.url);
});
