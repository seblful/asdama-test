import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { QueryPhoto } from "./QueryPhoto";

test("outlines each toy where the detector found it", () => {
  render(
    <QueryPhoto
      src="blob:x"
      alt="Фото"
      boxes={[
        { left: 0.1, top: 0.2, width: 0.5, height: 0.25 },
        { left: 0.5, top: 0, width: 0.5, height: 1 },
      ]}
    />,
  );

  const [first, second] = screen.getAllByTestId("toy-box");
  expect(first?.style.left).toBe("10%");
  expect(first?.style.height).toBe("25%");
  expect(second?.textContent).toBe("2игрушка 2");
});
