import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { makeCard, makePhoto } from "../../testing/fixtures";
import { renderWithQueries } from "../../testing/render";
import { AnswerGallery } from "./AnswerGallery";

const PHOTOS = [
  makePhoto({
    id: "a-0",
    outcome: "exact",
    truth: makeCard({ title: "демогоргон" }),
  }),
  makePhoto({
    id: "b-0",
    outcome: "missed",
    truth: makeCard({ title: "хамелеон" }),
  }),
  makePhoto({
    id: "c-0",
    outcome: "rejected",
    truth: makeCard({ title: "стела", in_base: false }),
  }),
];

test("shows the first rows of answers, and all of them on request", async () => {
  const many = Array.from({ length: 40 }, (_, i) =>
    makePhoto({ id: `m-${i}`, outcome: "exact" }),
  );
  renderWithQueries(<AnswerGallery photos={many} onSelect={vi.fn()} />);

  expect(
    screen.getAllByRole("button", { name: / — Найден точно$/ }),
  ).toHaveLength(32);
  await userEvent.click(
    screen.getByRole("button", { name: "Показать все 40" }),
  );

  expect(
    screen.getAllByRole("button", { name: / — Найден точно$/ }),
  ).toHaveLength(40);
});

test("picking an outcome shows only its photos, and a click searches one", async () => {
  const onSelect = vi.fn();
  renderWithQueries(<AnswerGallery photos={PHOTOS} onSelect={onSelect} />);

  await userEvent.click(screen.getByRole("button", { name: "Не найден 1" }));
  const thumbs = screen.getAllByRole("button", { name: / — / });
  expect(thumbs).toHaveLength(1);
  await userEvent.click(
    screen.getByRole("button", { name: "хамелеон — Не найден" }),
  );

  expect(onSelect).toHaveBeenCalledWith(PHOTOS[1]);
});

test("opens on the outcome asked for, the photo shown marked", () => {
  renderWithQueries(
    <AnswerGallery
      photos={PHOTOS}
      outcome="rejected"
      selectedId="c-0"
      onSelect={vi.fn()}
    />,
  );

  const thumbs = screen.getAllByRole("button", { name: / — / });
  expect(thumbs.map((thumb) => thumb.getAttribute("aria-label"))).toEqual([
    "стела — Верно: нет в базе",
  ]);
  expect(thumbs[0]?.getAttribute("aria-pressed")).toBe("true");
});
