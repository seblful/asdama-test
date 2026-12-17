import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Footer } from "./Footer";

test("says what the app is and what it is built on", () => {
  render(<Footer />);

  expect(screen.getByRole("contentinfo").textContent).toContain(
    "Grounding DINO",
  );
});
