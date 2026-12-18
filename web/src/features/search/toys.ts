import type { Match, SearchAnswer, ToyBox, Verdict } from "../../api/client";

/** One toy of the photo that has cards: its number on the photo, verdict and cards. */
export interface Toy {
  label: string;
  verdict: Verdict;
  matches: readonly Match[];
  box: ToyBox | null;
}

/**
 * List the toys an answer has cards for, numbered as the photo's boxes are: the
 * main toy 1, the other toys from the base after it.
 */
export function cardedToys(answer: SearchAnswer): Toy[] {
  const toys: Toy[] = [];
  const { verdict } = answer;
  if (
    (verdict === "found" || verdict === "ambiguous") &&
    answer.matches.length > 0
  ) {
    // The whole photo can match best; the detector's surest box then stands for the toy.
    const lone = answer.others.length === 0 ? answer.boxes[0] : undefined;
    toys.push({
      label: "1",
      verdict,
      matches: answer.matches,
      box: answer.box ?? lone ?? null,
    });
  }
  answer.others.forEach((toy, index) => {
    toys.push({
      label: String(index + 2),
      verdict: toy.verdict,
      matches: toy.matches,
      box: toy.box,
    });
  });
  return toys;
}
