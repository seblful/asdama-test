import { afterEach, expect, test, vi } from "vitest";
import { z } from "zod";
import {
  ApiContractError,
  ApiServerError,
  ApiUnreachableError,
  parseReply,
  reach,
} from "./reach";

afterEach(() => {
  vi.unstubAllGlobals();
});

function replyWith(response: Response | Error) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      if (response instanceof Error) {
        throw response;
      }
      return response;
    }),
  );
}

test("passes a JSON reply through with its status", async () => {
  replyWith(Response.json({ answer: 42 }));

  await expect(reach("/api/x")).resolves.toMatchObject({
    data: { answer: 42 },
    status: 200,
  });
});

test("a client error comes back for the caller to handle", async () => {
  replyWith(Response.json({ detail: "no" }, { status: 404 }));

  await expect(reach("/api/x")).resolves.toMatchObject({
    data: { detail: "no" },
    status: 404,
  });
});

test("a body that is not JSON comes back as null, not as a failure", async () => {
  replyWith(new Response("<html>Too large</html>", { status: 413 }));

  await expect(reach("/api/x")).resolves.toMatchObject({
    data: null,
    status: 413,
  });
});

test("a failed request becomes a message about the server being down", async () => {
  replyWith(new TypeError("Failed to fetch"));

  const failing = reach("/api/x");

  await expect(failing).rejects.toBeInstanceOf(ApiUnreachableError);
  await expect(failing).rejects.toThrow("Сервер не отвечает");
});

test("a proxy that cannot reach the API also means the server is down", async () => {
  replyWith(new Response("", { status: 502 }));

  await expect(reach("/api/x")).rejects.toBeInstanceOf(ApiUnreachableError);
});

test("a server error is told apart from a server that is down", async () => {
  replyWith(new Response("Internal Server Error", { status: 500 }));

  const failing = reach("/api/x");

  await expect(failing).rejects.toBeInstanceOf(ApiServerError);
  await expect(failing).rejects.toMatchObject({ status: 500 });
  await expect(failing).rejects.toThrow("HTTP 500");
});

test("a reply in the promised shape is parsed", () => {
  expect(parseReply(z.object({ n: z.number() }), { n: 1 })).toEqual({ n: 1 });
});

test("a reply in another shape fails loudly", () => {
  expect(() => parseReply(z.object({ n: z.number() }), { n: "1" })).toThrow(
    ApiContractError,
  );
});
