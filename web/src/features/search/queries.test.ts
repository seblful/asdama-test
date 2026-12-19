import { MutationObserver, QueryClient } from "@tanstack/react-query";
import { afterEach, expect, test, vi } from "vitest";
import { ApiContractError, ApiServerError } from "../../lib/reach";
import { stubApi } from "../../testing/api";
import { makeAnswer } from "../../testing/fixtures";
import { searchUpload, uploadSearchMutation } from "./queries";

afterEach(() => {
  vi.unstubAllGlobals();
});

const PHOTO = new File(["x"], "toy.jpg", { type: "image/jpeg" });

test("posts the photo as a form and returns the answer", async () => {
  const fetchMock = stubApi({ "POST /api/search": makeAnswer() });

  const answer = await searchUpload(PHOTO);

  expect(answer.verdict).toBe("found");
  const body = fetchMock.mock.calls[0]?.[1]?.body;
  expect(body instanceof FormData && body.get("photo")).toBeInstanceOf(File);
});

test("a file the API cannot read gets a plain explanation", async () => {
  stubApi({
    "POST /api/search": Response.json(
      { detail: "not an image" },
      { status: 415 },
    ),
  });

  await expect(searchUpload(PHOTO)).rejects.toThrow("JPG, PNG или WebP");
});

test("too large a photo gets a plain explanation", async () => {
  stubApi({
    "POST /api/search": Response.json({ detail: "too large" }, { status: 413 }),
  });

  await expect(searchUpload(PHOTO)).rejects.toThrow("Фото слишком большое");
});

test("an answer in a shape the app does not know fails loudly", async () => {
  stubApi({ "POST /api/search": { ...makeAnswer(), verdict: "maybe" } });

  await expect(searchUpload(PHOTO)).rejects.toBeInstanceOf(ApiContractError);
});

test("a failed search is not retried: each try reruns the models", async () => {
  const fetchMock = stubApi({
    "POST /api/search": () => new Response("boom", { status: 500 }),
  });
  const observer = new MutationObserver(
    new QueryClient(),
    uploadSearchMutation,
  );

  await expect(observer.mutate(PHOTO)).rejects.toBeInstanceOf(ApiServerError);
  expect(fetchMock).toHaveBeenCalledOnce();
});
