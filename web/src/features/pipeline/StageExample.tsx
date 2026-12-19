import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import type { CatalogCard, CheckedAnswer } from "../../api/client";
import { formatDuration, formatPercent, formatScore } from "../../lib/format";
import { PhotoFrame } from "../../ui/PhotoFrame";
import { Spinner } from "../../ui/Spinner";
import { StatusIcon } from "../../ui/StatusIcon";
import { pickExamples } from "../search/examples";
import { QueryPhoto } from "../search/QueryPhoto";
import { TruthCheck } from "../search/TruthCheck";
import { VERDICTS } from "../search/verdicts";
import { checkQuery, reviewPhotosQuery } from "../testset/queries";
import { ScoreBar } from "./ScoreBar";
import type { Stage } from "./stages";

/** A card the step weighed: its photo, its title and how it scored. */
function CardRow({
  card,
  children,
}: {
  card: CatalogCard;
  children: ReactNode;
}) {
  return (
    <li className="flex items-center gap-3">
      <img
        src={card.photo_url}
        alt=""
        className="h-14 w-10 shrink-0 rounded-md bg-zinc-100 object-cover"
      />
      <div className="min-w-0 flex-1">
        <p className="line-clamp-1 text-sm font-medium" title={card.title}>
          {card.title}
        </p>
        {children}
      </div>
    </li>
  );
}

/** What one step made of the example photo, and a line on how to read it. */
function StageDetail({
  stage,
  checked,
}: {
  stage: Stage;
  checked: CheckedAnswer;
}) {
  const { answer } = checked;
  const shortlist = answer.shortlist ?? [];
  if (stage.key === "detect") {
    const count = answer.boxes.length;
    return (
      <p className="text-pretty text-zinc-600">
        {count > 0
          ? `Игрушек на фото: ${count}, каждая в рамке. Дальше программа ищет карточку и для каждой игрушки, и для фото целиком.`
          : "Игрушек не видно — программа ищет по фото целиком."}
      </p>
    );
  }
  if (stage.key === "compare") {
    return (
      <div className="space-y-4">
        <ul className="space-y-3">
          {shortlist.map((item) => (
            <CardRow key={item.card.nm_id} card={item.card}>
              <ScoreBar
                value={item.similarity}
                threshold={answer.accept}
                label={`Сходство с «${item.card.title}»`}
                text={formatScore(item.similarity)}
              />
            </CardRow>
          ))}
        </ul>
        <p className="text-sm text-pretty text-zinc-500">
          Три самые похожие карточки базы идут на проверку. Чёрная черта —{" "}
          {formatScore(answer.accept)}: с неё сходство без проверки уже
          считалось бы ответом.
        </p>
      </div>
    );
  }
  if (stage.key === "verify") {
    const ran = shortlist.some((item) => item.chance !== null);
    if (!ran || answer.check_accept == null) {
      return (
        <p className="text-zinc-600">
          Gemini не ответила, поэтому решает сходство из шага 2.
        </p>
      );
    }
    return (
      <div className="space-y-4">
        <ul className="space-y-3">
          {shortlist.map((item) => (
            <CardRow key={item.card.nm_id} card={item.card}>
              <ScoreBar
                value={item.chance ?? 0}
                threshold={answer.check_accept ?? null}
                label={`Уверенность Gemini в «${item.card.title}»`}
                text={formatPercent(item.chance ?? 0)}
              />
            </CardRow>
          ))}
        </ul>
        <p className="text-sm text-pretty text-zinc-500">
          Gemini видит фото с пронумерованными рамками и эти карточки и выбирает
          одну или «ни одна». Ответом считается уверенность от{" "}
          {formatPercent(answer.check_accept)}.
        </p>
      </div>
    );
  }
  const verdict = VERDICTS[answer.verdict];
  return (
    <div className="space-y-4">
      <div className="flex items-start gap-3">
        <StatusIcon tone={verdict.tone} size="lg" />
        <div>
          <p className="font-semibold">{verdict.title}</p>
          <p className="mt-1 text-sm text-pretty text-zinc-500">
            {verdict.hint}
          </p>
        </div>
      </div>
      {answer.matches.length > 0 ? (
        <ul className="space-y-3">
          {answer.matches.map((match) => (
            <CardRow key={match.card.nm_id} card={match.card}>
              <p className="text-xs text-zinc-500">
                Артикул {match.card.nm_id}
              </p>
            </CardRow>
          ))}
        </ul>
      ) : null}
      <p className="text-sm text-zinc-500">
        Ответ за {formatDuration(answer.elapsed_ms)}.
      </p>
      <TruthCheck checked={checked} />
    </div>
  );
}

/**
 * One step shown on a real buyer's photo from the held-out reviews: the photo,
 * with the toys the detector found, beside what the step made of it.
 */
export function StageExample({ stage, id }: { stage: Stage; id: string }) {
  const photos = useQuery(reviewPhotosQuery);
  const photo = photos.data ? pickExamples(photos.data)[0]?.photo : undefined;
  const check = useQuery({
    ...checkQuery(photo?.id ?? ""),
    enabled: photo !== undefined,
  });
  const error = photos.error ?? check.error;
  return (
    <section
      id={id}
      aria-label={`Пример: ${stage.title}`}
      className="animate-rise rounded-3xl bg-white p-5 ring-1 ring-zinc-200"
    >
      <p className="text-xs font-medium tracking-wide text-zinc-400 uppercase">
        На фото из отзыва, которого программа не видела при настройке
      </p>
      <h3 className="mt-0.5 font-semibold">{stage.title}</h3>
      {error ? (
        <p role="alert" className="mt-4 text-sm text-critical">
          {error.message}
        </p>
      ) : null}
      {!error && !check.data ? (
        <p className="mt-4 flex items-center gap-3 text-sm text-zinc-500">
          <Spinner label="Поиск идёт" /> Ищем — Gemini отвечает за пару секунд.
        </p>
      ) : null}
      {check.data ? (
        <div className="mt-4 grid gap-6 md:grid-cols-[minmax(0,20rem)_1fr] md:items-start">
          <PhotoFrame>
            <QueryPhoto
              src={check.data.photo.image_url}
              alt="Фото покупателя из отзыва"
              marks={
                stage.key === "compare"
                  ? []
                  : check.data.answer.boxes.map((box, index) => ({
                      box,
                      label: String(index + 1),
                      matched: true,
                    }))
              }
            />
          </PhotoFrame>
          <StageDetail stage={stage} checked={check.data} />
        </div>
      ) : null}
    </section>
  );
}
