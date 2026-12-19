import { expect, test } from "vitest";
import { makeCard, makePhoto } from "../../testing/fixtures";
import { pickExamples } from "./examples";

const outside = makeCard({ in_base: false });

const PHOTOS = [
  makePhoto({ id: "missed", outcome: "missed" }),
  makePhoto({ id: "found", outcome: "exact" }),
  makePhoto({ id: "found-2", outcome: "exact" }),
  makePhoto({
    id: "variants",
    scene: "several_toys",
    outcome: "ambiguous_hit",
  }),
  makePhoto({ id: "alone", truth: outside, outcome: "rejected" }),
  makePhoto({
    id: "sibling",
    truth: outside,
    sibling_in_base: true,
    outcome: "rejected",
  }),
  makePhoto({ id: "among", scene: "several_toys", outcome: "exact" }),
  makePhoto({ id: "blank-shown", scene: "no_toy", outcome: "false_match" }),
  makePhoto({
    id: "blank",
    scene: "no_toy",
    packaged: true,
    outcome: "rejected",
  }),
];

test("picks the first right answer of each kind, in the task's order", () => {
  const examples = pickExamples(PHOTOS);

  expect(examples.map((example) => example.photo.id)).toEqual([
    "found",
    "variants",
    "sibling",
    "among",
    "blank",
  ]);
  expect(examples[0]?.title).toBe("Находит товар");
});

test("a kind with no photo is left out", () => {
  const examples = pickExamples(PHOTOS.filter((photo) => photo.id !== "blank"));

  expect(examples.map((example) => example.title)).not.toContain("Не гадает");
  expect(examples).toHaveLength(4);
});

test("an unlabelled photo counts as one toy", () => {
  const photo = makePhoto({ id: "plain", scene: null, outcome: "exact" });

  expect(pickExamples([photo]).map((example) => example.photo.id)).toEqual([
    "plain",
  ]);
});

test("no photos, no examples", () => {
  expect(pickExamples([])).toEqual([]);
});

test("a toy that cannot be made out is shown by a photo of it in packaging", () => {
  const elsewhere = makePhoto({
    id: "sign",
    scene: "no_toy",
    outcome: "rejected",
  });
  const parcel = makePhoto({
    id: "parcel",
    scene: "no_toy",
    packaged: true,
    outcome: "rejected",
  });

  const titles = (photos: ReturnType<typeof makePhoto>[]) =>
    pickExamples(photos).map((example) => [example.title, example.photo.id]);

  expect(titles([elsewhere])).toEqual([]);
  expect(titles([elsewhere, parcel])).toEqual([["Не гадает", "parcel"]]);
});

test("a toy found is shown by a photo where only that toy was seen", () => {
  const split = makePhoto({ id: "split", outcome: "exact", toys: 2 });
  const clean = makePhoto({ id: "clean", outcome: "exact", toys: 1 });

  expect(pickExamples([split, clean])[0]?.photo.id).toBe("clean");
});
