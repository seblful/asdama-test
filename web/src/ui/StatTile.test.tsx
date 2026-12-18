import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { StatTile } from "./StatTile";

test("shows the number with its label and hint", () => {
  render(
    <StatTile label="Верная карточка первая" value="73%" hint="из 78 фото" />,
  );

  expect(screen.getByText("73%")).toBeDefined();
  expect(screen.getByText("Верная карточка первая")).toBeDefined();
  expect(screen.getByText("из 78 фото")).toBeDefined();
});

test("a tone marks the number as right answers or errors", () => {
  const { container } = render(
    <StatTile label="Показывает чужую карточку" value="6%" tone="critical" />,
  );

  expect(
    container.querySelector("[data-tone]")?.getAttribute("data-tone"),
  ).toBe("critical");
});

test("without a tone, no mark", () => {
  const { container } = render(<StatTile label="Фото" value="146" />);

  expect(container.querySelector("[data-tone]")).toBeNull();
});
