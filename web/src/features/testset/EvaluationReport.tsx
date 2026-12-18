import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useRef, useState } from "react";
import type { EdgeSummary, EvaluationSummary, Outcome } from "../../api/client";
import { formatPercent, formatScore } from "../../lib/format";
import { SegmentedControl } from "../../ui/SegmentedControl";
import { StatTile } from "../../ui/StatTile";
import { StatusIcon } from "../../ui/StatusIcon";
import { OutcomeBars } from "./OutcomeBars";
import { IN_BASE, NOT_IN_BASE, OUTCOMES } from "./outcomes";
import { PhotoThumb } from "./PhotoThumb";
import { reviewPhotosQuery, summaryQuery } from "./queries";

// Eight rows of photos at most until asked for all, so the page has an end.
const FIRST_PHOTOS = 32;

/**
 * The three numbers a shop owner asks first: is the toy found, is a toy from
 * elsewhere refused, how often is a wrong card shown; then what the caution costs.
 */
function Headline({ totals }: { totals: EvaluationSummary }) {
  const photos = totals.photos_in_base + totals.photos_not_in_base;
  const wrong = totals.wrong + totals.false_match;
  const variants =
    totals.ambiguous_hit > 0
      ? `; ещё ${totals.ambiguous_hit} — среди вариантов`
      : "";
  return (
    <section aria-label="Главное" className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatTile
          tone="good"
          label="Находит товар из базы"
          value={formatPercent(totals.exact / totals.photos_in_base)}
          hint={`${totals.exact} из ${totals.photos_in_base} фото${variants}`}
        />
        <StatTile
          tone="good"
          label="Говорит «нет в базе», если товара нет"
          value={formatPercent(totals.rejected / totals.photos_not_in_base)}
          hint={`${totals.rejected} из ${totals.photos_not_in_base} фото товаров не из базы`}
        />
        <StatTile
          tone="critical"
          label="Показывает чужую карточку"
          value={formatPercent(wrong / photos)}
          hint={`${wrong} из ${photos} фото`}
        />
      </div>
      <p className="max-w-3xl text-pretty text-zinc-600">
        Программа осторожна: если не уверена, отвечает «не найден», а не
        показывает чужую карточку. Цена осторожности —{" "}
        {formatPercent(totals.missed / totals.photos_in_base)} фото товаров из
        базы она не узнаёт: чаще всего игрушку в пакете, издалека или почти
        неотличимую от соседа по серии.
      </p>
      {totals.checker && totals.search_score != null ? (
        <p className="max-w-3xl text-pretty text-zinc-600">
          Три самые похожие карточки перепроверяет модель Gemini: она замечает
          цвет, детали и позы, которыми отличаются похожие игрушки. С проверкой
          сбалансированная оценка — {formatScore(totals.score)}, без неё —{" "}
          {formatScore(totals.search_score)}.
        </p>
      ) : null}
    </section>
  );
}

/** The numbers a specialist checks, folded away so they do not crowd the rest. */
function Specifics({ totals }: { totals: EvaluationSummary }) {
  return (
    <details className="text-sm text-zinc-500">
      <summary className="w-fit cursor-pointer font-medium text-zinc-700 select-none hover:text-zinc-900">
        Подробнее для специалистов
      </summary>
      <ul className="mt-3 max-w-3xl list-disc space-y-1.5 pl-5 text-pretty">
        <li>
          Верная карточка первая в списке — {formatPercent(totals.top1)}, среди
          первых трёх — {formatPercent(totals.top3)} из {totals.photos_in_base}{" "}
          фото товаров из базы.
        </li>
        <li>
          Пороги подобраны на другой половине фото: товар найден от сходства{" "}
          {formatScore(totals.accept)}, точный ответ — если лучшая карточка
          опережает вторую не меньше чем на {formatScore(totals.margin)}.
        </li>
        {totals.check_accept != null && totals.check_margin != null ? (
          <li>
            Модель Gemini считает товар найденным, если уверена в карточке не
            меньше чем на {formatPercent(totals.check_accept)}; точный ответ —
            если вторая карточка отстаёт хотя бы на{" "}
            {Math.round(totals.check_margin * 100)} процентных пунктов.
          </li>
        ) : null}
        <li>
          Сбалансированная оценка, среднее долей найденных и отклонённых —{" "}
          {formatScore(totals.score)}.
        </li>
      </ul>
    </details>
  );
}

/** How the search copes with photos of several toys and photos of none. */
function EdgeCases({ edges }: { edges: EdgeSummary }) {
  return (
    <section aria-labelledby="edges" className="space-y-4">
      <div className="space-y-1">
        <h2 id="edges" className="text-xl font-semibold tracking-tight">
          Сложные фото
        </h2>
        <p className="text-zinc-500">
          Покупатели снимают игрушку рядом с другими покупками, в пакете или
          так, что её не узнать. Каждое фото проверили два разметчика.
        </p>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <StatTile
          label="Несколько игрушек — купленная найдена"
          value={formatPercent(edges.multi_found)}
          hint={`из ${edges.multi} фото, где рядом другие игрушки; в ответе в среднем ${edges.multi_items.toFixed(1).replace(".", ",")} карточки`}
        />
        <StatTile
          label="Одна игрушка — без лишних карточек"
          value={formatPercent(1 - edges.extra_items)}
          hint={`из ${edges.single} фото одной игрушки`}
        />
        <StatTile
          label="Игрушку не узнать — карточка не показана"
          value={formatPercent(edges.no_toy_quiet)}
          hint={`из ${edges.no_toy} фото: закрытые коробки, пакеты, размытые кадры; на ${formatPercent(edges.no_toy_unclear)} из них сказано «игрушку не рассмотреть»`}
        />
      </div>
    </section>
  );
}

/** How the search did on every held-out photo, and each answer to look at. */
export function EvaluationReport() {
  const summary = useQuery(summaryQuery);
  const photos = useQuery(reviewPhotosQuery);
  const [outcome, setOutcome] = useState<Outcome | "all">("all");
  const [expanded, setExpanded] = useState(false);
  const gallery = useRef<HTMLElement>(null);

  if (summary.isError || photos.isError) {
    return (
      <p className="text-critical">
        {(summary.error ?? photos.error)?.message}
      </p>
    );
  }
  if (summary.isPending || photos.isPending) {
    return <div className="h-96 animate-pulse rounded-3xl bg-zinc-200/60" />;
  }
  if (summary.data === null) {
    return (
      <p className="rounded-3xl bg-white p-8 text-zinc-600 ring-1 ring-zinc-200">
        Оценка ещё не запускалась: выполните <code>asdama-test evaluate</code>.
      </p>
    );
  }
  const totals = summary.data;
  const counts = (key: Outcome) =>
    photos.data.filter((photo) => photo.outcome === key).length;
  const shown = photos.data.filter(
    (photo) => outcome === "all" || photo.outcome === outcome,
  );
  const visible = expanded ? shown : shown.slice(0, FIRST_PHOTOS);

  function filter(picked: Outcome | "all") {
    setOutcome(picked);
    setExpanded(false);
  }

  return (
    <div className="space-y-12">
      <Headline totals={totals} />

      <section aria-labelledby="answers" className="space-y-4">
        <div className="space-y-1">
          <h2 id="answers" className="text-xl font-semibold tracking-tight">
            Как программа ответила
          </h2>
          <p className="text-zinc-500">
            Зелёный — верный ответ, красный — чужая карточка. Нажмите на часть
            полосы, чтобы увидеть эти фото.
          </p>
        </div>
        <OutcomeBars
          summary={totals}
          selected={outcome === "all" ? undefined : outcome}
          onSelect={(picked) => {
            filter(picked ?? "all");
            if (picked) {
              gallery.current?.scrollIntoView({
                behavior: "smooth",
                block: "start",
              });
            }
          }}
        />
        <Specifics totals={totals} />
      </section>

      {totals.edges ? <EdgeCases edges={totals.edges} /> : null}

      <section
        ref={gallery}
        aria-labelledby="gallery"
        className="scroll-mt-24 space-y-5"
      >
        <div className="space-y-1">
          <h2 id="gallery" className="text-xl font-semibold tracking-tight">
            Каждый ответ
          </h2>
          <p className="text-zinc-500">
            Нажмите на фото, чтобы посмотреть ответ программы.
          </p>
        </div>
        <SegmentedControl
          label="Какие ответы показать"
          value={outcome}
          onChange={filter}
          segments={[
            { value: "all", label: "Все", count: photos.data.length },
            ...[...IN_BASE, ...NOT_IN_BASE].map((key) => ({
              value: key,
              label: OUTCOMES[key].label,
              count: counts(key),
            })),
          ]}
        />
        <ul className="grid grid-cols-4 gap-3 sm:grid-cols-6 lg:grid-cols-8">
          {visible.map((photo) => (
            <li key={photo.id}>
              <Link
                to="/"
                search={{ photo: photo.id }}
                className="group block rounded-2xl"
                aria-label={`${photo.truth.title} — ${
                  photo.outcome ? OUTCOMES[photo.outcome].label : "без оценки"
                }`}
                title={
                  photo.outcome ? OUTCOMES[photo.outcome].verdict : undefined
                }
              >
                <PhotoThumb
                  photo={photo}
                  badge={
                    photo.outcome ? (
                      <StatusIcon tone={OUTCOMES[photo.outcome].tone} />
                    ) : null
                  }
                />
              </Link>
            </li>
          ))}
        </ul>
        {shown.length > FIRST_PHOTOS ? (
          <div className="flex justify-center">
            <button
              type="button"
              onClick={() => setExpanded(!expanded)}
              className="rounded-full bg-white px-5 py-2 text-sm font-medium ring-1 ring-zinc-200 transition hover:bg-zinc-100"
            >
              {expanded ? "Свернуть" : `Показать все ${shown.length}`}
            </button>
          </div>
        ) : null}
      </section>
    </div>
  );
}
