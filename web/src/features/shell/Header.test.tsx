import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { renderWithRouter } from "../../testing/render";
import { Header } from "./Header";

test("links the three pages and marks the current one", async () => {
  renderWithRouter(<Header />, "/base");

  const base = await screen.findByRole("link", { name: "Тестовая база" });
  expect(base.getAttribute("aria-current")).toBe("page");
  expect(screen.getByRole("link", { name: "Поиск" }).getAttribute("href")).toBe(
    "/",
  );
  expect(
    screen.getByRole("link", { name: "Проверка" }).getAttribute("href"),
  ).toBe("/check");
});
