import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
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
