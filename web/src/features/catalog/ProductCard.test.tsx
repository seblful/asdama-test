import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { makeCard } from "../../testing/fixtures";
import { Article, ProductCard, WildberriesLink } from "./ProductCard";

test("a tile shows the card's exact title, article, link and photo", () => {
  const card = makeCard();
  render(<ProductCard card={card} />);

  expect(screen.getByRole("heading").textContent).toBe(card.title);
  expect(screen.getByText(String(card.nm_id))).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Wildberries" }).getAttribute("href"),
  ).toBe(card.url);
  expect(screen.getByRole("img").getAttribute("src")).toBe(card.photo_url);
});

test("the article can be copied, the link names its site in full", () => {
  const card = makeCard();
  render(
    <>
      <Article nmId={card.nm_id} />
      <WildberriesLink card={card} />
    </>,
  );

  expect(
    screen.getByRole("button", { name: `Скопировать артикул ${card.nm_id}` }),
  ).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Открыть на Wildberries" })
      .getAttribute("href"),
  ).toBe(card.url);
});
