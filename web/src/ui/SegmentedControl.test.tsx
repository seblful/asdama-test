import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { SegmentedControl } from "./SegmentedControl";

test("marks the chosen segment and reports a new choice", async () => {
  const onChange = vi.fn();
  render(
    <SegmentedControl
      label="Фильтр"
      value="all"
      onChange={onChange}
      segments={[
        { value: "all", label: "Все", count: 169 },
        { value: "in", label: "Есть в базе", count: 78 },
      ]}
    />,
  );

  expect(
    screen
      .getByRole("button", { name: "Все 169" })
      .getAttribute("aria-pressed"),
  ).toBe("true");
  await userEvent.click(screen.getByRole("button", { name: "Есть в базе 78" }));

  expect(onChange).toHaveBeenCalledWith("in");
});
