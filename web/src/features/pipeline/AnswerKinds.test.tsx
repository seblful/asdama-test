import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { AnswerKinds } from "./AnswerKinds";

test("lists the five answers the search can give", () => {
  render(<AnswerKinds />);

  expect(screen.getAllByRole("listitem")).toHaveLength(5);
  expect(screen.getByText("Товар найден")).toBeDefined();
  expect(screen.getByText("Игрушку не рассмотреть")).toBeDefined();
});
