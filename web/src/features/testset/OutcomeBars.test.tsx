import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { makeSummary } from "../../testing/fixtures";
import { OutcomeBars } from "./OutcomeBars";

test("each block is as wide as its share and names its count", () => {
  render(<OutcomeBars summary={makeSummary()} onSelect={vi.fn()} />);

  const exact = screen.getByRole("button", {
    name: "Найден точно: 42 фото, 54%",
  });
  expect(exact.style.flex).toBe("42 1 0%");
  expect(exact.textContent).toContain("54%");
  expect(
    screen.getByRole("button", { name: "Верно: нет в базе: 79 фото, 87%" }),
  ).toBeDefined();
});

test("a narrow block leaves its percentage to the tooltip and legend", () => {
  render(<OutcomeBars summary={makeSummary()} onSelect={vi.fn()} />);

  const wrong = screen.getByRole("button", {
    name: "Чужая карточка: 1 фото, 1%",
  });
  expect(wrong.querySelector("[aria-hidden]")?.textContent).toBe(
    "Чужая карточка: 1 фото · 1%",
  );
});

test("an outcome with no photos draws no block", () => {
  render(
    <OutcomeBars summary={makeSummary({ wrong: 0 })} onSelect={vi.fn()} />,
  );

  expect(
    screen.queryByRole("button", { name: /Чужая карточка: 0/ }),
  ).toBeNull();
});

test("clicking a block picks its outcome, clicking it again clears it", async () => {
  const onSelect = vi.fn();
  const { rerender } = render(
    <OutcomeBars summary={makeSummary()} onSelect={onSelect} />,
  );
  await userEvent.click(screen.getByRole("button", { name: /^Не найден: 33/ }));
  expect(onSelect).toHaveBeenLastCalledWith("missed");

  rerender(
    <OutcomeBars
      summary={makeSummary()}
      selected="missed"
      onSelect={onSelect}
    />,
  );
  await userEvent.click(screen.getByRole("button", { name: /^Не найден: 33/ }));

  expect(onSelect).toHaveBeenLastCalledWith(undefined);
});
