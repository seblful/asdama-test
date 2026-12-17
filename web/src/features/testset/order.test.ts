import { expect, test } from "vitest";
import { makeCard, makePhoto } from "../../testing/fixtures";
import { interleaveByCard } from "./order";

test("every card shows once before any shows twice", () => {
  const photos = [1, 1, 1, 2, 3, 3].map((nm, i) =>
    makePhoto({ id: `p${i}`, truth: makeCard({ nm_id: nm }) }),
  );

  const ordered = interleaveByCard(photos);

  expect(ordered).toHaveLength(6);
  expect(new Set(ordered.slice(0, 3).map((p) => p.truth.nm_id)).size).toBe(3);
  expect(new Set(ordered.map((p) => p.id)).size).toBe(6);
});
