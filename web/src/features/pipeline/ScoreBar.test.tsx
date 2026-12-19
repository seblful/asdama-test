import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { ScoreBar } from "./ScoreBar";

test("marks a score past the threshold as passing", () => {
  render(<ScoreBar value={0.99} threshold={0.97} label="Gemini" text="99%" />);

  const meter = screen.getByRole("meter", { name: "Gemini" });
  expect(meter.getAttribute("aria-valuetext")).toBe("99%");
  expect(meter.dataset.passes).toBe("true");
  expect(screen.getByTestId("threshold").style.left).toBe("97%");
});

test("marks a score below the threshold as falling short", () => {
  render(<ScoreBar value={0.9} threshold={0.97} label="Gemini" text="90%" />);

  expect(screen.getByRole("meter").dataset.passes).toBe("false");
});

test("draws no tick without a threshold", () => {
  render(
    <ScoreBar value={-0.2} threshold={null} label="Сходство" text="−0,2" />,
  );

  expect(screen.queryByTestId("threshold")).toBeNull();
});
