import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { renderWithRouter } from "../../testing/render";
import { Header } from "./Header";

test("links the pages and marks the current one", async () => {
  renderWithRouter(<Header />, "/base");

  const base = await screen.findByRole("link", { name: "База товаров" });
  expect(base.getAttribute("aria-current")).toBe("page");
  expect(screen.getByRole("link", { name: "Поиск" }).getAttribute("href")).toBe(
    "/",
  );
  expect(
    screen.getByRole("link", { name: "Точность" }).getAttribute("href"),
  ).toBe("/check");
  expect(
    screen.getByRole("link", { name: "Как работает" }).getAttribute("href"),
  ).toBe("/how");
});
