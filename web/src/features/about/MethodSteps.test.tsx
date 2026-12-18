import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { MethodSteps } from "./MethodSteps";

test("explains the search in four plain steps, each naming its technique", () => {
  render(<MethodSteps />);

  expect(
    screen.getByRole("heading", { level: 2, name: "Как это работает" }),
  ).toBeDefined();
  expect(screen.getAllByRole("listitem")).toHaveLength(4);
  expect(screen.getByText("YOLOE-26 s, дообученный на Ozon")).toBeDefined();
  expect(screen.getByText("Gemini decision 2 через Pydantic AI")).toBeDefined();
});
