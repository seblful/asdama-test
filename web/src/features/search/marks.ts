import type { SearchAnswer, ToyBox } from "../../api/client";
import { cardedToys } from "./toys";

/** A toy outlined on the photo, numbered as the answer lists it. */
export interface ToyMark {
  box: ToyBox;
  label: string;
  matched: boolean;
}

/**
 * Number the toys of an answer as the answer lists them: the main toy 1, other toys
 * from the base after it, and toys that match no card marked with a question mark.
 * A main toy with no card is still outlined where it is.
 */
export function toyMarks(answer: SearchAnswer): ToyMark[] {
  const toys = cardedToys(answer);
  const marks: ToyMark[] = toys.flatMap((toy) =>
    toy.box ? [{ box: toy.box, label: toy.label, matched: true }] : [],
  );
  if (toys[0]?.label !== "1" && answer.box) {
    marks.unshift({ box: answer.box, label: "1", matched: false });
  }
  for (const box of answer.unmatched) {
    marks.push({ box, label: "?", matched: false });
  }
  return marks;
}

/** Count the toys an answer speaks of: the main one, the others and the strangers. */
export function toyCount(answer: SearchAnswer): number {
  if (answer.boxes.length === 0) {
    return 0;
  }
  const main = answer.box !== null || answer.matches.length > 0 ? 1 : 0;
  const counted = main + answer.others.length + answer.unmatched.length;
  return Math.max(counted, 1);
}
