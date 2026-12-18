import { expect, test } from "vitest";
import { makeAnswer, makeCard } from "../../testing/fixtures";
import { cardedToys } from "./toys";

const LEFT = { left: 0, top: 0, width: 0.5, height: 1 };
const RIGHT = { left: 0.5, top: 0, width: 0.5, height: 1 };

test("numbers the main toy 1 and the other toys after it", () => {
  const other = { card: makeCard({ nm_id: 2 }), score: 0.2 };
  const answer = makeAnswer({
    box: LEFT,
    others: [{ verdict: "ambiguous", matches: [other], box: RIGHT }],
  });

  const toys = cardedToys(answer);

  expect(toys.map((toy) => [toy.label, toy.verdict, toy.box])).toEqual([
    ["1", "found", LEFT],
    ["2", "ambiguous", RIGHT],
  ]);
  expect(toys[1]?.matches).toEqual([other]);
});

test("a toy matched by the whole photo takes the surest box", () => {
  const answer = makeAnswer({ box: null, boxes: [RIGHT, LEFT] });

  expect(cardedToys(answer)[0]?.box).toEqual(RIGHT);
});

test("an answer with no card has no toys to show", () => {
  for (const verdict of ["not_found", "unclear", "no_toy"] as const) {
    expect(cardedToys(makeAnswer({ verdict, matches: [] }))).toEqual([]);
  }
});
