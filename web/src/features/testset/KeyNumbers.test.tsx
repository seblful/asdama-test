import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { makeSummary } from "../../testing/fixtures";
import { KeyNumbers } from "./KeyNumbers";

test("gives the found, the told-apart and the wrong share", () => {
  render(
    <KeyNumbers
      totals={makeSummary({
        photos_in_base: 72,
        photos_not_in_base: 72,
        exact: 54,
        ambiguous_hit: 0,
        wrong: 0,
        rejected: 70,
        false_match: 2,
      })}
    />,
  );

  expect(screen.getByText("75%")).toBeDefined();
  expect(screen.getByText("97%")).toBeDefined();
  expect(screen.getByText("1%")).toBeDefined();
  expect(screen.getByText("2 из 144 фото")).toBeDefined();
});
