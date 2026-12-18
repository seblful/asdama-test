import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { MethodSteps } from "./MethodSteps";

test("explains the search in three plain steps, each naming its technique", () => {
  render(<MethodSteps />);

  expect(
    screen.getByRole("heading", { level: 2, name: "Как это работает" }),
  ).toBeDefined();
  expect(screen.getAllByRole("listitem")).toHaveLength(3);
  expect(screen.getByText("Детектор Grounding DINO")).toBeDefined();
});
