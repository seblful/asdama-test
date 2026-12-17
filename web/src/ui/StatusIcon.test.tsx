import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { StatusIcon } from "./StatusIcon";

test("each tone has its own shape, not only its own colour", () => {
  const tones = ["good", "warning", "serious", "critical", "neutral"] as const;

  const shapes = tones.map((tone) => {
    const { container, unmount } = render(<StatusIcon tone={tone} />);
    const shape = container.querySelector("svg")?.innerHTML;
    unmount();
    return shape;
  });

  expect(new Set(shapes).size).toBe(tones.length);
});
