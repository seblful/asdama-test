import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { makeCard, makePhoto } from "../../testing/fixtures";
import { renderWithRouter } from "../../testing/render";
import { ExamplePhotos } from "./ExamplePhotos";

const FOUND = makePhoto({ id: "found", outcome: "exact" });
const ABSENT = makePhoto({
  id: "absent",
  truth: makeCard({ in_base: false }),
  sibling_in_base: true,
  outcome: "rejected",
});

test("offers one photo per kind of answer and searches the one clicked", async () => {
  const onSelect = vi.fn();
  renderWithRouter(
    <ExamplePhotos photos={[FOUND, ABSENT]} onSelect={onSelect} />,
  );

  await userEvent.click(
    await screen.findByRole("button", { name: /^Говорит, что товара нет/ }),
  );

  expect(screen.getAllByRole("button")).toHaveLength(2);
  expect(onSelect).toHaveBeenCalledWith(ABSENT);
});

test("holds the rows while the photos load", async () => {
  renderWithRouter(<ExamplePhotos onSelect={vi.fn()} />);

  expect(await screen.findByText("Посмотрите на примерах")).toBeDefined();
  expect(screen.getAllByRole("listitem")).toHaveLength(5);
  expect(screen.queryByRole("button")).toBeNull();
});

test("points to every answer, the wrong ones too", async () => {
  renderWithRouter(<ExamplePhotos photos={[FOUND]} onSelect={vi.fn()} />);

  expect(
    (
      await screen.findByRole("link", { name: "на странице «Точность»" })
    ).getAttribute("href"),
  ).toBe("/check");
});
