import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import * as icons from "./icons";

test("every icon is decorative and sized by its caller", () => {
  for (const Icon of Object.values(icons)) {
    const { container, unmount } = render(<Icon className="size-9" />);
    const svg = container.querySelector("svg");

    expect(svg?.getAttribute("aria-hidden")).toBe("true");
    expect(svg?.getAttribute("class")).toBe("size-9");
    unmount();
  }
});
