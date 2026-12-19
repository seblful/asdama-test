import type { ReviewPhoto } from "../../api/client";

/** A buyer's photo that shows one kind of answer, and what that answer is. */
export interface Example {
  title: string;
  text: string;
  photo: ReviewPhoto;
}

interface Kind {
  title: string;
  text: string;
  fits: (photo: ReviewPhoto) => boolean;
}

/** Whether a photo shows one toy, or was never labelled and is taken to. */
function single(photo: ReviewPhoto): boolean {
  return photo.scene !== "several_toys" && photo.scene !== "no_toy";
}

// The answers the task asks for, then the hard photos a shop gets most. Each example
// is a photo the evaluation judged right, so it shows the answer it is named after;
// the misses are on the evaluation page for anyone to look at.
const KINDS: readonly Kind[] = [
  {
    title: "Находит товар",
    text: "Игрушка из базы — её карточка с названием, артикулом и ссылкой",
    // One toy seen: a detector that took part of the toy for a second one would
    // muddle the example every step of the search is shown on.
    fits: (photo) =>
      single(photo) && photo.outcome === "exact" && (photo.toys ?? 1) === 1,
  },
  {
    title: "Предлагает варианты",
    text: "Похожих карточек несколько — показывает до трёх",
    fits: (photo) => photo.outcome === "ambiguous_hit",
  },
  {
    title: "Говорит, что товара нет",
    text: "Игрушки нет в базе — похожую чужую карточку не подставляет",
    fits: (photo) =>
      single(photo) && photo.outcome === "rejected" && photo.sibling_in_base,
  },
  {
    title: "Находит покупку среди других",
    text: "Рядом другие игрушки и вещи — находит купленную",
    fits: (photo) =>
      photo.scene === "several_toys" && photo.outcome === "exact",
  },
  {
    title: "Не гадает",
    text: "Игрушка в упаковке — просит переснять, а не гадает",
    // In packaging: a labelled photo with no toy can also be of something else
    // altogether, which is no example of a toy that cannot be made out.
    fits: (photo) =>
      photo.scene === "no_toy" &&
      photo.packaged === true &&
      photo.outcome === "rejected",
  },
];

/** Pick a different photo for each kind of answer, skipping kinds with none. */
export function pickExamples(photos: readonly ReviewPhoto[]): Example[] {
  const used = new Set<string>();
  const examples: Example[] = [];
  for (const { title, text, fits } of KINDS) {
    const photo = photos.find(
      (candidate) => !used.has(candidate.id) && fits(candidate),
    );
    if (photo) {
      used.add(photo.id);
      examples.push({ title, text, photo });
    }
  }
  return examples;
}
