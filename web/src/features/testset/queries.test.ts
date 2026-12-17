import { QueryClient } from "@tanstack/react-query";
import { afterEach, expect, test, vi } from "vitest";
import { stubApi } from "../../testing/api";
import { makeChecked, makeSummary } from "../../testing/fixtures";
import { checkQuery, summaryQuery } from "./queries";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("a summary that was never computed is null, not an error", async () => {
  stubApi({
    "GET /api/testset/summary": Response.json(
      { detail: "no" },
      { status: 404 },
    ),
  });

  await expect(new QueryClient().fetchQuery(summaryQuery)).resolves.toBeNull();
});

test("the summary comes through as the API sends it", async () => {
  stubApi({ "GET /api/testset/summary": makeSummary() });

  const summary = await new QueryClient().fetchQuery(summaryQuery);

  expect(summary?.exact).toBe(42);
});

test("checking a photo posts to its search route", async () => {
  const fetchMock = stubApi({
    "POST /api/testset/abc-0/search": makeChecked(),
  });

  const checked = await new QueryClient().fetchQuery(checkQuery("abc-0"));

  expect(checked.outcome).toBe("exact");
  expect(fetchMock).toHaveBeenCalledOnce();
});

test("checking an unknown photo fails with a reason", async () => {
  stubApi({});

  await expect(
    new QueryClient().fetchQuery(checkQuery("nope")),
  ).rejects.toThrow("Такого фото нет среди тестовых.");
});
