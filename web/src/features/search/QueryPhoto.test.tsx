import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { QueryPhoto } from "./QueryPhoto";

test("outlines each toy where the detector found it, numbered as in the answer", () => {
  render(
    <QueryPhoto
      src="blob:x"
      alt="Фото"
      marks={[
        {
          box: { left: 0.1, top: 0.2, width: 0.5, height: 0.25 },
          label: "1",
          matched: true,
        },
        {
          box: { left: 0.5, top: 0, width: 0.5, height: 1 },
          label: "?",
          matched: false,
        },
      ]}
    />,
  );

  const [first, second] = screen.getAllByTestId("toy-box");
  expect(first?.style.left).toBe("10%");
  expect(first?.style.height).toBe("25%");
  expect(first?.textContent).toBe("1игрушка 1");
  expect(second?.className).toContain("border-dashed");
  expect(second?.textContent).toContain("не похожая ни на одну карточку");
});

test("with several toys to show, a box picks whose card is shown", async () => {
  const onPick = vi.fn();
  const box = { left: 0, top: 0, width: 0.5, height: 0.5 };
  render(
    <QueryPhoto
      src="blob:x"
      alt="Фото"
      marks={[
        { box, label: "1", matched: true },
        { box, label: "2", matched: true },
        { box, label: "?", matched: false },
      ]}
      selected="1"
      onPick={onPick}
    />,
  );

  await userEvent.click(
    screen.getByRole("button", { name: "Показать карточку игрушки 2" }),
  );

  expect(onPick).toHaveBeenCalledWith("2");
  expect(
    screen
      .getByRole("button", { name: "Показать карточку игрушки 1" })
      .getAttribute("aria-pressed"),
  ).toBe("true");
  expect(screen.getAllByRole("button")).toHaveLength(2);
});

test("with one toy, the box is only a mark", () => {
  render(
    <QueryPhoto
      src="blob:x"
      alt="Фото"
      marks={[
        {
          box: { left: 0, top: 0, width: 1, height: 1 },
          label: "1",
          matched: true,
        },
      ]}
      selected="1"
      onPick={vi.fn()}
    />,
  );

  expect(screen.queryByRole("button")).toBeNull();
});
