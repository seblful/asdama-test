import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { stubApi } from "../../testing/api";
import {
  makeAnswer,
  makeCard,
  makeChecked,
  makePhoto,
} from "../../testing/fixtures";
import { renderWithRouter } from "../../testing/render";
import { PhotoSearch } from "./PhotoSearch";

beforeEach(() => {
  // jsdom has no object URLs; the preview only needs some address.
  vi.stubGlobal(
    "URL",
    Object.assign(URL, {
      createObjectURL: vi.fn(() => "blob:preview"),
      revokeObjectURL: vi.fn(),
    }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

/** Keep the chosen review photo in state, as the route keeps it in the URL. */
function Page({ initial }: { initial?: string }) {
  const [photoId, setPhotoId] = useState(initial);
  return <PhotoSearch photoId={photoId} onPhotoChange={setPhotoId} />;
}

const PHOTO = makePhoto({
  id: "r1-0",
  truth: makeCard({ nm_id: 7, title: "стела Припять", in_base: false }),
});

test("a buyer's photo of each answer is one click away, before and after a search", async () => {
  const exact = makePhoto({
    id: "e1-0",
    truth: makeCard({ title: "демогоргон" }),
  });
  const absent = {
    ...PHOTO,
    outcome: "rejected" as const,
    sibling_in_base: true,
  };
  stubApi({
    "GET /api/testset": [exact, absent],
    "POST /api/testset/e1-0/search": makeChecked({ photo: exact }),
    "POST /api/testset/r1-0/search": makeChecked({
      photo: absent,
      outcome: "rejected",
      answer: makeAnswer({ verdict: "not_found", matches: [], boxes: [] }),
    }),
  });
  renderWithRouter(<Page />);

  await userEvent.click(
    await screen.findByRole("button", { name: /^Находит товар/ }),
  );
  expect(await screen.findByText("Товар найден")).toBeDefined();

  // The examples stay, the one shown marked, so the next needs one click.
  const next = screen.getByRole("button", { name: /^Говорит, что товара нет/ });
  expect(
    screen
      .getByRole("button", { name: /^Находит товар/ })
      .getAttribute("aria-pressed"),
  ).toBe("true");
  await userEvent.click(next);

  expect(
    await screen.findByText("Товар не найден в тестовой базе"),
  ).toBeDefined();
  expect(next.getAttribute("aria-pressed")).toBe("true");
});

test("every buyer photo is below the examples, and a click searches it", async () => {
  stubApi({
    "GET /api/testset": [PHOTO],
    "POST /api/testset/r1-0/search": makeChecked({ photo: PHOTO }),
  });
  renderWithRouter(<Page />);

  await userEvent.click(
    await screen.findByRole("button", { name: "стела Припять — Найден точно" }),
  );

  expect(await screen.findByText("Товар найден")).toBeDefined();
  expect(
    screen
      .getByRole("button", { name: "стела Припять — Найден точно" })
      .getAttribute("aria-pressed"),
  ).toBe("true");
});

test("an uploaded photo is searched and answered with its card", async () => {
  const fetchMock = stubApi({
    "GET /api/testset": [PHOTO],
    "POST /api/search": makeAnswer(),
  });
  renderWithRouter(<Page />);

  await userEvent.upload(
    await screen.findByLabelText("Выбрать фото"),
    new File(["x"], "toy.jpg", { type: "image/jpeg" }),
  );

  expect(await screen.findByText("Товар найден")).toBeDefined();
  expect(
    screen.getByRole("img", { name: "Ваше фото" }).getAttribute("src"),
  ).toBe("blob:preview");
  expect(screen.getByText("toy.jpg")).toBeDefined();
  expect(fetchMock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(
    true,
  );
});

test("a buyer's photo is searched and checked against the card they got", async () => {
  const checked = makeChecked({
    photo: PHOTO,
    outcome: "rejected",
    answer: makeAnswer({ verdict: "not_found", matches: [], boxes: [] }),
  });
  stubApi({
    "GET /api/testset": [PHOTO],
    "POST /api/testset/r1-0/search": checked,
  });
  renderWithRouter(<Page initial="r1-0" />);

  expect(
    await screen.findByText("Товар не найден в тестовой базе"),
  ).toBeDefined();
  expect(
    screen.getByText("Ответ верный: этого товара нет в базе"),
  ).toBeDefined();
  expect(
    screen.getByRole("img", { name: "Фото покупателя из отзыва" }),
  ).toBeDefined();
});

test("a photo named in the address is searched on arrival", async () => {
  stubApi({
    "GET /api/testset": [PHOTO],
    "POST /api/testset/r1-0/search": makeChecked({ photo: PHOTO }),
  });

  renderWithRouter(<Page initial="r1-0" />);

  expect(
    await screen.findByText("Ответ верный: это товар покупателя"),
  ).toBeDefined();
});

test("an unreadable upload explains what to send instead", async () => {
  stubApi({
    "GET /api/testset": [],
    "POST /api/search": Response.json({ detail: "no" }, { status: 415 }),
  });
  renderWithRouter(<Page />);

  await userEvent.upload(
    await screen.findByLabelText("Выбрать фото"),
    new File(["x"], "toy.heic", { type: "image/heic" }),
  );

  expect(await screen.findByText(/JPG, PNG или WebP/)).toBeDefined();
});
