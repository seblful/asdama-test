import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { makePhoto } from "../../testing/fixtures";
import { PhotoThumb } from "./PhotoThumb";

test("shows the photo and its badge", () => {
  const photo = makePhoto();
  render(<PhotoThumb photo={photo} badge="в базе" />);

  expect(screen.getByRole("img").getAttribute("src")).toBe(photo.image_url);
  expect(screen.getByText("в базе")).toBeDefined();
});
