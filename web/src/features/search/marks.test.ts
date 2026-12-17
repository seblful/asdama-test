import { expect, test } from "vitest";
import { makeAnswer, makeCard } from "../../testing/fixtures";
import { toyCount, toyMarks } from "./marks";

const LEFT = { left: 0, top: 0, width: 0.5, height: 1 };
const RIGHT = { left: 0.5, top: 0, width: 0.5, height: 1 };
const CORNER = { left: 0.8, top: 0.8, width: 0.2, height: 0.2 };

test("numbers the main toy, the other toys, then marks the strangers", () => {
  const answer = makeAnswer({
    box: LEFT,
    others: [
      {
        verdict: "found",
        matches: [{ card: makeCard({ nm_id: 2 }), score: 0.2 }],
        box: RIGHT,
      },
    ],
    unmatched: [CORNER],
    boxes: [LEFT, RIGHT, CORNER],
  });

  expect(toyMarks(answer)).toEqual([
    { box: LEFT, label: "1", matched: true },
    { box: RIGHT, label: "2", matched: true },
    { box: CORNER, label: "?", matched: false },
  ]);
  expect(toyCount(answer)).toBe(3);
});

test("a toy matched by the whole photo is marked by the surest box", () => {
  const answer = makeAnswer({ box: null, boxes: [RIGHT, LEFT] });

  expect(toyMarks(answer)).toEqual([{ box: RIGHT, label: "1", matched: true }]);
});

test("a toy not found is outlined but not counted as matched", () => {
  const answer = makeAnswer({ verdict: "not_found", matches: [], box: LEFT });

  expect(toyMarks(answer)).toEqual([{ box: LEFT, label: "1", matched: false }]);
});

test("no toy means no marks and nothing to count", () => {
  const answer = makeAnswer({
    verdict: "no_toy",
    matches: [],
    box: null,
    boxes: [],
  });

  expect(toyMarks(answer)).toEqual([]);
  expect(toyCount(answer)).toBe(0);
});
