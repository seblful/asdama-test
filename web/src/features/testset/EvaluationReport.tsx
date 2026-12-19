import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import type { EdgeSummary, EvaluationSummary } from "../../api/client";
import { formatPercent, formatScore } from "../../lib/format";
import { StatTile } from "../../ui/StatTile";
import { KeyNumbers } from "./KeyNumbers";
import { OutcomeBars } from "./OutcomeBars";
import { summaryQuery } from "./queries";

/**
 * The three numbers a shop owner asks first: is the toy found, is a toy from
 * elsewhere refused, how often is a wrong card shown; then what the caution costs.
 */
function Headline({ totals }: { totals: EvaluationSummary }) {
  return (
    <section aria-label="Главное" className="space-y-5">
      <KeyNumbers totals={totals} />
      <p className="max-w-3xl text-pretty text-zinc-600">
        Программа осторожна: если не уверена, отвечает «не найден», а не
        показывает чужую карточку. Цена осторожности —{" "}
        {formatPercent(totals.missed / totals.photos_in_base)} фото товаров из
        базы она не узнаёт: чаще всего игрушку в пакете, издалека или почти
        неотличимую от соседа по серии.
      </p>
      {totals.checker && totals.search_score != null ? (
        <p className="max-w-3xl text-pretty text-zinc-600">
          С перепроверкой Gemini сбалансированная оценка —{" "}
          {formatScore(totals.score)}, без неё —{" "}
          {formatScore(totals.search_score)}. Что проверяет Gemini, показано{" "}
          <Link
            to="/how"
            className="font-medium text-zinc-900 underline decoration-zinc-300 underline-offset-4 hover:decoration-zinc-900"
          >
            на странице «Как работает»
          </Link>
          .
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
          label="Игрушку не узнать — чужая карточка не показана"
          value={formatPercent(edges.no_toy_quiet)}
          hint={`из ${edges.no_toy} фото: закрытые коробки, пакеты, размытые кадры; на ${formatPercent(edges.no_toy_unclear)} из них сказано «игрушку не рассмотреть»`}
        />
      </div>
    </section>
  );
}

/** How the search did on the held-out photos; each answer is on the search page. */
export function EvaluationReport() {
  const summary = useQuery(summaryQuery);
  const navigate = useNavigate();

  if (summary.isError) {
    return <p className="text-critical">{summary.error.message}</p>;
  }
  if (summary.isPending) {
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
            полосы, чтобы открыть эти фото на странице «Поиск».
          </p>
        </div>
        <OutcomeBars
          summary={totals}
          onSelect={(picked) => {
            if (picked) {
              void navigate({ to: "/", search: { answers: picked } });
            }
          }}
        />
        <Specifics totals={totals} />
      </section>

      {totals.edges ? <EdgeCases edges={totals.edges} /> : null}
    </div>
  );
}
