import type { ReviewPhoto } from "../../api/client";

/** Scatter article numbers: neighbours are often poses of one series. */
function scatter(nmId: number): number {
  return Math.imul(nmId, 2654435761) >>> 0;
}

/**
 * Order photos so the first ones show many different toys: one photo of each card
 * in a fixed shuffled order, then a second of each, and so on.
 */
export function interleaveByCard(
  photos: readonly ReviewPhoto[],
): ReviewPhoto[] {
  const byCard = new Map<number, ReviewPhoto[]>();
  for (const photo of photos) {
    const queue = byCard.get(photo.truth.nm_id);
    if (queue) {
      queue.push(photo);
    } else {
      byCard.set(photo.truth.nm_id, [photo]);
    }
  }
  const queues = [...byCard.entries()]
    .sort(([a], [b]) => scatter(a) - scatter(b))
    .map(([, queue]) => queue);
  const ordered: ReviewPhoto[] = [];
  for (let round = 0; ordered.length < photos.length; round += 1) {
    for (const queue of queues) {
      const photo = queue[round];
      if (photo) {
        ordered.push(photo);
      }
    }
  }
  return ordered;
}
