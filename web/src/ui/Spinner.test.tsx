import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Spinner } from "./Spinner";

test("names the work it waits for", () => {
  render(<Spinner label="Ищем игрушку" />);

  expect(
    screen.getByRole("progressbar", { name: "Ищем игрушку" }),
  ).toBeDefined();
});
