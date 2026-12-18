import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import type { EdgeSummary, Outcome } from "../../api/client";
import { formatPercent, formatScore } from "../../lib/format";
import { SegmentedControl } from "../../ui/SegmentedControl";
import { StatTile } from "../../ui/StatTile";
import { StatusIcon } from "../../ui/StatusIcon";
import { OutcomeBars } from "./OutcomeBars";
import { IN_BASE, NOT_IN_BASE, OUTCOMES } from "./outcomes";
import { PhotoThumb } from "./PhotoThumb";
import { reviewPhotosQuery, summaryQuery } from "./queries";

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

  return (
    <div className="space-y-12">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatTile
          label="Фото из отзывов"
          value={String(totals.photos_in_base + totals.photos_not_in_base)}
          hint={`${totals.photos_in_base} — товар есть в базе, ${totals.photos_not_in_base} — нет`}
        />
        <StatTile
          label="Верная карточка — первая в списке"
          value={formatPercent(totals.top1)}
          hint={`из ${totals.photos_in_base} фото товаров из базы`}
        />
        <StatTile
          label="Верная карточка — среди первых трёх"
          value={formatPercent(totals.top3)}
          hint={`из тех же ${totals.photos_in_base} фото`}
        />
      </div>

      <section aria-labelledby="answers" className="space-y-4">
        <div className="space-y-1">
          <h2 id="answers" className="text-xl font-semibold tracking-tight">
            Как программа ответила
          </h2>
          <p className="text-zinc-500">
            Пороги подобраны на другой половине фото: принять — от{" "}
            {formatScore(totals.accept)}, точный ответ — отрыв от второй
            карточки не меньше {formatScore(totals.margin)}. Программа чаще
            честно говорит «не найден», чем ошибается с карточкой.
          </p>
        </div>
        <OutcomeBars
          summary={totals}
          selected={outcome === "all" ? undefined : outcome}
          onSelect={(picked) => setOutcome(picked ?? "all")}
        />
      </section>

      {totals.edges ? <EdgeCases edges={totals.edges} /> : null}

      <section aria-labelledby="gallery" className="space-y-5">
        <div className="space-y-1">
          <h2 id="gallery" className="text-xl font-semibold tracking-tight">
            Каждый ответ
          </h2>
          <p className="text-zinc-500">
            Нажмите на фото, чтобы повторить поиск.
          </p>
        </div>
        <SegmentedControl
          label="Какие ответы показать"
          value={outcome}
          onChange={setOutcome}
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
          {shown.map((photo) => (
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
      </section>
    </div>
  );
}
