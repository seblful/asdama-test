import type { SearchAnswer, ToyBox } from "../../api/client";

/** A toy outlined on the photo, numbered as the answer lists it. */
export interface ToyMark {
  box: ToyBox;
  label: string;
  matched: boolean;
}

/**
 * Number the toys of an answer as the answer lists them: the main toy 1, other toys
 * from the base after it, and toys that match no card marked with a question mark.
 */
export function toyMarks(answer: SearchAnswer): ToyMark[] {
  const found = answer.verdict === "found" || answer.verdict === "ambiguous";
  // The whole photo can match best; the detector's surest box then stands for the toy.
  const main =
    answer.box ??
    (found && answer.others.length === 0 ? answer.boxes[0] : undefined);
  const marks: ToyMark[] = main
    ? [{ box: main, label: "1", matched: found }]
    : [];
  answer.others.forEach((toy, index) => {
    if (toy.box) {
      marks.push({ box: toy.box, label: String(index + 2), matched: true });
    }
  });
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
