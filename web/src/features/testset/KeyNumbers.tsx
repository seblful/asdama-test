import type { EvaluationSummary } from "../../api/client";
import { formatPercent } from "../../lib/format";
import { StatTile } from "../../ui/StatTile";

/**
 * The three numbers a shop owner asks first: is the toy found, is a toy from
 * elsewhere told apart, how often is a wrong card shown.
 */
export function KeyNumbers({ totals }: { totals: EvaluationSummary }) {
  const photos = totals.photos_in_base + totals.photos_not_in_base;
  const wrong = totals.wrong + totals.false_match;
  const variants =
    totals.ambiguous_hit > 0
      ? `; ещё ${totals.ambiguous_hit} — среди вариантов`
      : "";
  return (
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
  );
}
