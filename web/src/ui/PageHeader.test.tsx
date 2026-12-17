import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { PageHeader } from "./PageHeader";

test("shows the title as the page heading, with its lead", () => {
  render(<PageHeader title="Тестовая база">150 карточек</PageHeader>);

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Тестовая база",
  );
  expect(screen.getByText("150 карточек")).toBeDefined();
});
