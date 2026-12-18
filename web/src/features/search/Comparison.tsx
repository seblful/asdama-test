import { useState } from "react";
import type { SearchAnswer } from "../../api/client";
import { formatDuration, type PluralForms, plural } from "../../lib/format";
import { FrameLabel } from "../../ui/PhotoFrame";
import { SegmentedControl } from "../../ui/SegmentedControl";
import { CardColumn, type CardSide } from "./CardColumn";
import { toyCount, toyMarks } from "./marks";
import { PhotoDrop } from "./PhotoDrop";
import { QueryPhoto } from "./QueryPhoto";
import { Seam, type SeamState } from "./Seam";
import { cardedToys, type Toy } from "./toys";
import { VARIANTS, VERDICTS } from "./verdicts";

/** The photo being searched: where it comes from and what to call it. */
export interface Subject {
  src: string;
  alt: string;
  label: string;
  caption?: string;
}

const TOYS: PluralForms = { one: "игрушка", few: "игрушки", many: "игрушек" };
const STRANGERS: PluralForms = {
  one: "игрушка не похожа",
  few: "игрушки не похожи",
  many: "игрушек не похожи",
};

/** Say how many toys the answer saw and how long it took. */
function meta(answer: SearchAnswer): string {
  const toys = toyCount(answer);
  const seen =
    toys === 0 ? "Игрушка не выделена" : `${toys} ${plural(toys, TOYS)}`;
  return `${seen} · ответ за ${formatDuration(answer.elapsed_ms)}`;
}

/** The seam's verdict on one toy with cards. */
function toyVerdict(toy: Toy): SeamState {
  const verdict = VERDICTS[toy.verdict];
  const count = toy.matches.length;
  const short =
    toy.verdict === "ambiguous"
      ? `${count} ${plural(count, VARIANTS)}`
      : verdict.short;
  return { kind: "verdict", tone: verdict.tone, short, title: verdict.title };
}

/**
 * The buyer's photo and the card it matches, side by side, with the verdict on the
 * seam between them, so a match can be judged by eye. With several toys in the
 * photo, a toy is picked by its box or its tab and its card is shown.
 */
export function Comparison({
  subject,
  answer,
  pending,
  error,
  onRetry,
  onFile,
}: {
  subject?: Subject;
  answer?: SearchAnswer;
  pending: boolean;
  error?: Error | null;
  onRetry?: () => void;
  onFile: (file: File) => void;
}) {
  const [picked, setPicked] = useState("1");
  const settled = pending || error ? undefined : answer;
  const toys = settled ? cardedToys(settled) : [];
  const toy = toys.find((candidate) => candidate.label === picked) ?? toys[0];

  let side: CardSide = { kind: "idle" };
  let seam: SeamState = { kind: "idle" };
  if (pending) {
    side = { kind: "pending" };
    seam = { kind: "pending" };
  } else if (error) {
    side = { kind: "error", message: error.message, onRetry };
    seam = { kind: "error" };
  } else if (settled && toy) {
    side = {
      kind: "cards",
      matches: toy.matches,
      accept: settled.accept,
      checkAccept: settled.check_accept ?? null,
    };
    seam = toyVerdict(toy);
  } else if (settled) {
    const verdict =
      settled.verdict === "unclear" || settled.verdict === "no_toy"
        ? settled.verdict
        : "not_found";
    side = {
      kind: "empty",
      verdict,
      nearest: settled.nearest,
      accept: settled.accept,
      checkAccept: settled.check_accept ?? null,
    };
    const { tone, short, title } = VERDICTS[verdict];
    seam = { kind: "verdict", tone, short, title };
  }

  const idle = side.kind === "idle";
  const strangers = settled?.unmatched.length ?? 0;
  const heading =
    toy && toys.length > 1 ? (
      <SegmentedControl
        label="Чью карточку показать"
        value={toy.label}
        onChange={setPicked}
        segments={toys.map((candidate) => ({
          value: candidate.label,
          label: `Игрушка ${candidate.label}`,
        }))}
      />
    ) : (
      <FrameLabel className="lg:self-end">Карточка на Wildberries</FrameLabel>
    );

  return (
    <div
      aria-busy={pending}
      className="grid grid-cols-[minmax(0,23rem)] justify-center gap-y-6 lg:grid-cols-[minmax(0,23rem)_7rem_minmax(0,23rem)] lg:gap-y-3"
    >
      <PhotoDrop
        onFile={onFile}
        label={subject?.label ?? "Фото игрушки"}
        className="lg:col-start-1 lg:row-span-3 lg:row-start-1 lg:grid lg:grid-rows-subgrid"
        caption={
          <>
            {subject?.caption ? (
              <p className="truncate">{subject.caption}</p>
            ) : null}
            {settled ? <p>{meta(settled)}</p> : null}
            {strangers > 0 ? (
              <p>
                Ещё {strangers} {plural(strangers, STRANGERS)} ни на одну
                карточку — {strangers === 1 ? "обведена" : "обведены"}{" "}
                пунктиром.
              </p>
            ) : null}
          </>
        }
      >
        {subject ? (
          <QueryPhoto
            key={subject.src}
            src={subject.src}
            alt={subject.alt}
            marks={settled ? toyMarks(settled) : []}
            scanning={pending}
            selected={toy?.label}
            onPick={setPicked}
          />
        ) : null}
      </PhotoDrop>
      {/* On a phone, an empty card frame would fill a screen with nothing to see. */}
      <Seam
        className={`lg:col-start-2 lg:row-start-2 ${idle ? "max-lg:hidden" : ""}`}
        state={seam}
      />
      <CardColumn
        key={toy?.label ?? side.kind}
        className={`lg:col-start-3 lg:row-span-3 lg:row-start-1 lg:grid lg:grid-rows-subgrid ${idle ? "max-lg:hidden" : ""}`}
        heading={heading}
        side={side}
      />
    </div>
  );
}
