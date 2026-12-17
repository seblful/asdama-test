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
