import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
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

/** One step of the walkthrough: its number, what it does, and what it saw. */
function Step({
  number,
  title,
  caption,
  children,
}: {
  number: number;
  title: string;
  caption: string;
  children: ReactNode;
}) {
  return (
    <section
      aria-label={`Шаг ${number}: ${title}`}
      className="animate-rise flex flex-col rounded-3xl bg-white p-4 ring-1 ring-zinc-200"
    >
      <p className="text-xs font-medium tracking-wide text-zinc-400 uppercase">
        Шаг {number}
      </p>
      <h3 className="font-semibold">{title}</h3>
      <div className="mt-3 flex-1">{children}</div>
      <p className="mt-3 text-xs text-pretty text-zinc-500">{caption}</p>
    </section>
  );
}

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
        className="h-12 w-9 shrink-0 rounded-md bg-zinc-100 object-cover"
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

/** What each step made of one held-out photo, from the photo to the answer. */
function Steps({ checked }: { checked: CheckedAnswer }) {
  const { answer } = checked;
  const shortlist = answer.shortlist ?? [];
  const ranChecker = shortlist.some((item) => item.chance !== null);
  const marks = answer.boxes.map((box, index) => ({
    box,
    label: String(index + 1),
    matched: true,
  }));
  const verdict = VERDICTS[answer.verdict];
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Step
          number={1}
          title="Находит игрушки"
          caption={
            marks.length > 0
              ? `Игрушек на фото: ${marks.length}. Дальше программа смотрит и на каждую, и на фото целиком.`
              : "Игрушек не видно — программа смотрит на фото целиком."
          }
        >
          <PhotoFrame>
            <QueryPhoto
              src={checked.photo.image_url}
              alt="Фото покупателя из отзыва"
              marks={marks}
            />
          </PhotoFrame>
        </Step>
        <Step
          number={2}
          title="Ищет похожие карточки"
          caption={`Три самые похожие карточки базы идут на проверку. Чёрная черта — ${formatScore(answer.accept)}: с неё сходство без проверки уже считалось бы ответом.`}
        >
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
        </Step>
        <Step
          number={3}
          title="Перепроверяет"
          caption={
            ranChecker && answer.check_accept != null
              ? `Уверенность Gemini, что это тот самый товар. Решает она: ответом считается от ${formatPercent(answer.check_accept)}.`
              : "Gemini не ответила, поэтому решает сходство из шага 2."
          }
        >
          {ranChecker ? (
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
          ) : (
            <p className="text-sm text-zinc-500">Проверки не было.</p>
          )}
        </Step>
        <Step
          number={4}
          title="Отвечает"
          caption={`Ответ за ${formatDuration(answer.elapsed_ms)}.`}
        >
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
            <ul className="mt-4 space-y-3">
              {answer.matches.map((match) => (
                <CardRow key={match.card.nm_id} card={match.card}>
                  <p className="text-xs text-zinc-500">
                    Артикул {match.card.nm_id}
                  </p>
                </CardRow>
              ))}
            </ul>
          ) : null}
        </Step>
      </div>
      <TruthCheck checked={checked} />
    </div>
  );
}

/**
 * The four steps run live on a buyer's photo from the held-out reviews: a few
 * photos, one per kind of answer, to choose from, and what each step made of it.
 */
export function Walkthrough() {
  const photos = useQuery(reviewPhotosQuery);
  const examples = photos.data ? pickExamples(photos.data) : [];
  const [chosen, setChosen] = useState<string>();
  const photoId = chosen ?? examples[0]?.photo.id;
  const check = useQuery({
    ...checkQuery(photoId ?? ""),
    enabled: photoId !== undefined,
  });
  return (
    <section aria-labelledby="walkthrough" className="space-y-4">
      <div className="space-y-1">
        <h2 id="walkthrough" className="text-xl font-semibold tracking-tight">
          Пример по шагам
        </h2>
        <p className="text-zinc-500">
          Фото из отзыва, которое программа не видела при настройке. Выберите
          пример — поиск пройдёт заново.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        {examples.map((example) => (
          <button
            key={example.photo.id}
            type="button"
            aria-pressed={example.photo.id === photoId}
            onClick={() => setChosen(example.photo.id)}
            className="flex items-center gap-2 rounded-full bg-white py-1 pr-3.5 pl-1 text-sm font-medium ring-1 ring-zinc-200 transition hover:ring-zinc-300 aria-pressed:bg-zinc-900 aria-pressed:text-white aria-pressed:ring-zinc-900"
          >
            <img
              src={example.photo.image_url}
              alt=""
              className="size-7 rounded-full object-cover"
            />
            {example.title}
          </button>
        ))}
      </div>
      {check.isFetching ? (
        <p className="flex items-center gap-3 text-sm text-zinc-500">
          <Spinner label="Поиск идёт" /> Ищем — Gemini отвечает за пару секунд.
        </p>
      ) : null}
      {check.error ? (
        <p role="alert" className="text-sm text-critical">
          {check.error.message}
        </p>
      ) : null}
      {check.data && !check.isFetching ? <Steps checked={check.data} /> : null}
    </section>
  );
}
