const RU = "ru-RU";

/** Format a share between 0 and 1 as a whole percent, as in "73%". */
export function formatPercent(share: number): string {
  return `${Math.round(share * 100)}%`;
}

/** Format a duration in milliseconds the way a person reads it: "420 мс", "1,4 с". */
export function formatDuration(ms: number): string {
  if (ms < 1000) {
    return `${Math.round(ms)} мс`;
  }
  const seconds = new Intl.NumberFormat(RU, { maximumFractionDigits: 1 });
  return `${seconds.format(ms / 1000)} с`;
}

/** Format a similarity score with three decimals and a Russian decimal comma. */
export function formatScore(score: number): string {
  return new Intl.NumberFormat(RU, {
    minimumFractionDigits: 3,
    maximumFractionDigits: 3,
  }).format(score);
}

/** The three Russian plural forms of a noun: 1 карточка, 2 карточки, 5 карточек. */
export interface PluralForms {
  one: string;
  few: string;
  many: string;
}

/** Pick the plural form that agrees with `count`. */
export function plural(count: number, forms: PluralForms): string {
  const rule = new Intl.PluralRules(RU).select(count);
  if (rule === "one") {
    return forms.one;
  }
  return rule === "few" ? forms.few : forms.many;
}
