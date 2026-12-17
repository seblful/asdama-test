import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { makeCard, makePhoto } from "../../testing/fixtures";
import { ReviewPhotoPicker } from "./ReviewPhotoPicker";

const PHOTOS = Array.from({ length: 30 }, (_, i) =>
  makePhoto({
    id: `p${i}`,
    truth: makeCard({ nm_id: i, title: `игрушка ${i}`, in_base: i < 10 }),
  }),
);

test("filters photos by whether their toy is in the base", async () => {
  const user = userEvent.setup();
  render(<ReviewPhotoPicker photos={PHOTOS} onSelect={vi.fn()} />);

  expect(screen.getAllByRole("img")).toHaveLength(24);
  await user.click(screen.getByRole("button", { name: "В базе 10" }));
  expect(screen.getAllByText("в базе")).toHaveLength(10);
  await user.click(screen.getByRole("button", { name: "Нет в базе 20" }));
  expect(screen.getAllByText("нет в базе")).toHaveLength(20);
});

test("shows every photo on request", async () => {
  render(<ReviewPhotoPicker photos={PHOTOS} onSelect={vi.fn()} />);

  await userEvent.click(
    screen.getByRole("button", { name: "Показать все 30" }),
  );

  expect(screen.getAllByRole("img")).toHaveLength(30);
});

test("a click picks the photo and marks it chosen", async () => {
  const onSelect = vi.fn();
  const few = PHOTOS.slice(0, 8);
  render(
    <ReviewPhotoPicker photos={few} selectedId="p3" onSelect={onSelect} />,
  );

  await userEvent.click(
    screen.getByRole("button", { name: "игрушка 5 — товар есть в базе" }),
  );

  expect(onSelect).toHaveBeenCalledWith(PHOTOS[5]);
  expect(
    screen
      .getByRole("button", { name: "игрушка 3 — товар есть в базе" })
      .getAttribute("aria-pressed"),
  ).toBe("true");
});

test("filters the hard photos: several toys, or one that cannot be recognised", async () => {
  const user = userEvent.setup();
  const photos = [
    makePhoto({ id: "a", scene: "several_toys" }),
    makePhoto({ id: "b", scene: "no_toy" }),
    makePhoto({ id: "c" }),
  ];
  render(<ReviewPhotoPicker photos={photos} onSelect={vi.fn()} />);

  await user.click(screen.getByRole("button", { name: "Не узнать 1" }));
  expect(screen.getAllByText("не узнать")).toHaveLength(1);
  await user.click(screen.getByRole("button", { name: "Несколько игрушек 1" }));
  expect(screen.getAllByRole("img")).toHaveLength(1);
  await user.click(screen.getByRole("button", { name: "В базе 2" }));
  expect(screen.getAllByText("в базе")).toHaveLength(2);
});
