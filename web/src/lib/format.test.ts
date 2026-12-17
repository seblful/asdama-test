import { expect, test } from "vitest";
import { formatDuration, formatPercent, formatScore, plural } from "./format";

test("shares round to whole percents", () => {
  expect(formatPercent(0.7307)).toBe("73%");
  expect(formatPercent(1)).toBe("100%");
});

test("short durations read in milliseconds, long ones in seconds", () => {
  expect(formatDuration(420)).toBe("420 мс");
  expect(formatDuration(1420)).toBe("1,4 с");
});

test("scores keep three decimals with a decimal comma", () => {
  expect(formatScore(0.17)).toBe("0,170");
});

test("nouns agree with the number", () => {
  const forms = { one: "фото", few: "фото", many: "фото" };
  const cards = { one: "карточка", few: "карточки", many: "карточек" };

  expect(plural(1, cards)).toBe("карточка");
  expect(plural(3, cards)).toBe("карточки");
  expect(plural(150, cards)).toBe("карточек");
  expect(plural(21, cards)).toBe("карточка");
  expect(plural(5, forms)).toBe("фото");
});
