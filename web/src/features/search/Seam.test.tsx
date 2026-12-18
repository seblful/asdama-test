import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Seam } from "./Seam";

test("a verdict is a mark and a word, and a heading for screen readers", () => {
  const { container } = render(
    <Seam
      state={{
        kind: "verdict",
        tone: "good",
        short: "Найден",
        title: "Товар найден",
      }}
    />,
  );

  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe(
    "Товар найден",
  );
  expect(screen.getByRole("status").textContent).toBe("Найден");
  expect(container.querySelector("[data-tone=good]")).not.toBeNull();
});

test("while searching it spins; before, it only points the way", () => {
  const { rerender } = render(<Seam state={{ kind: "pending" }} />);
  expect(
    screen.getByRole("progressbar", { name: "Ищем игрушку" }),
  ).toBeDefined();

  rerender(<Seam state={{ kind: "idle" }} />);
  expect(screen.queryByRole("heading")).toBeNull();
  expect(screen.getByRole("status").textContent).toBe("");
});
