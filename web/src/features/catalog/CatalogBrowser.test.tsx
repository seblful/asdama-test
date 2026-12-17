import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { stubApi } from "../../testing/api";
import { makeCard } from "../../testing/fixtures";
import { renderWithQueries } from "../../testing/render";
import { CatalogBrowser } from "./CatalogBrowser";

afterEach(() => {
  vi.unstubAllGlobals();
});

const CARDS = [
  makeCard({ nm_id: 1, imt_id: 7, title: "демогоргон игрушка" }),
  makeCard({ nm_id: 2, imt_id: 7, title: "meccha chameleon поза стоя" }),
  makeCard({ nm_id: 31, imt_id: 9, title: "стела Припять" }),
];

test("lists every card of the base with its counts", async () => {
  stubApi({ "GET /api/cards": CARDS });

  renderWithQueries(<CatalogBrowser />);

  expect(await screen.findAllByRole("article")).toHaveLength(3);
  expect(screen.getByText(/карточки/).textContent).toContain(
    "2 товарные группы",
  );
});

test("filters by title or by article number", async () => {
  const user = userEvent.setup();
  stubApi({ "GET /api/cards": CARDS });
  renderWithQueries(<CatalogBrowser />);
  const field = await screen.findByRole("searchbox", {
    name: "Название или артикул",
  });

  await user.type(field, "ПРИПЯТЬ");
  expect(screen.getAllByRole("article")).toHaveLength(1);

  await user.clear(field);
  await user.type(field, "2");
  expect(screen.getByRole("heading").textContent).toBe(
    "meccha chameleon поза стоя",
  );

  await user.type(field, "x");
  expect(screen.getByText("Ничего не нашлось по запросу «2x»")).toBeDefined();
});

test("says so when the API is down", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }),
  );

  renderWithQueries(<CatalogBrowser />);

  expect(await screen.findByText(/Сервер не отвечает/)).toBeDefined();
});
