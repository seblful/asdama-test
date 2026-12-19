import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { makeCard, makeChecked, makePhoto } from "../../testing/fixtures";
import { TruthCheck } from "./TruthCheck";

test("an exact answer is confirmed against the buyer's card", () => {
  render(<TruthCheck checked={makeChecked()} />);

  expect(screen.getByText("Ответ верный: это товар покупателя")).toBeDefined();
  expect(screen.getByText(/578485649 · есть в тестовой базе/)).toBeDefined();
});

test("a card the base sells under another number names that card", () => {
  const photo = makePhoto({
    truth: makeCard({ in_base: false }),
    same_as: makeCard({
      nm_id: 903990779,
      title: "губозакаточная машинка мини",
    }),
  });

  render(<TruthCheck checked={makeChecked({ photo, outcome: "exact" })} />);

  expect(
    screen.getByText(
      /в тестовой базе тот же товар — «губозакаточная машинка мини»/,
    ),
  ).toBeDefined();
});

test("a false match outside the base names the series nearby", () => {
  const photo = makePhoto({
    truth: makeCard({ in_base: false }),
    sibling_in_base: true,
  });

  render(
    <TruthCheck checked={makeChecked({ photo, outcome: "false_match" })} />,
  );

  expect(
    screen.getByText(/товара нет в базе, но показана карточка/),
  ).toBeDefined();
  expect(screen.getByText(/там есть товары той же серии/)).toBeDefined();
});

test("a photo whose toy cannot be recognised is right with no card or its own", () => {
  const photo = makePhoto({ scene: "no_toy" });

  const { unmount } = render(
    <TruthCheck checked={makeChecked({ photo, outcome: "rejected" })} />,
  );
  expect(
    screen.getByText(
      "Ответ верный: игрушку на фото не узнать, и карточка не показана",
    ),
  ).toBeDefined();
  expect(
    screen.getByText(/верно ничего не показывать или показать её/),
  ).toBeDefined();
  unmount();

  render(<TruthCheck checked={makeChecked({ photo, outcome: "exact" })} />);
  expect(
    screen.getByText(
      "Ответ верный: игрушку на фото трудно узнать, но показана карточка покупателя",
    ),
  ).toBeDefined();
});

test("a photo whose toy cannot be recognised is wrong with another card", () => {
  const photo = makePhoto({ scene: "no_toy" });

  render(
    <TruthCheck checked={makeChecked({ photo, outcome: "false_match" })} />,
  );

  expect(
    screen.getByText("Ошибка: игрушку на фото не узнать, но показана карточка"),
  ).toBeDefined();
});
