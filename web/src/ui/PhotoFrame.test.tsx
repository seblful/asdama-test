import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { PhotoFrame } from "./PhotoFrame";

test("frames its content as a solid 3:4 panel", () => {
  const { container } = render(
    <PhotoFrame>
      <img alt="фото" src="blob:x" />
    </PhotoFrame>,
  );

  expect(screen.getByRole("img")).toBeDefined();
  expect(container.firstElementChild?.className).toContain("aspect-[3/4]");
  expect(container.firstElementChild?.className).toContain("ring-1");
});

test("dashed, it marks a place still to fill", () => {
  const { container } = render(<PhotoFrame dashed />);

  expect(container.firstElementChild?.className).toContain("border-dashed");
});
