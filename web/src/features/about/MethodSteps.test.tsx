import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { MethodSteps } from "./MethodSteps";

test("explains the search in three ordered steps", () => {
  render(<MethodSteps />);

  expect(screen.getAllByRole("listitem")).toHaveLength(3);
  expect(screen.getByText(/Grounding DINO/)).toBeDefined();
});
