import { afterEach, expect, test, vi } from "vitest";
import { stubApi } from "../../testing/api";
import { makeAnswer } from "../../testing/fixtures";
import { searchUpload } from "./queries";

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
