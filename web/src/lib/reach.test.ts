import { expect, test } from "vitest";
import { ApiUnreachableError, reach } from "./reach";

test("passes the reply through", async () => {
  await expect(reach(async () => 42)).resolves.toBe(42);
});

test("a failed request becomes a message about the server", async () => {
  const failing = reach(async () => {
    throw new TypeError("Failed to fetch");
  });

  await expect(failing).rejects.toBeInstanceOf(ApiUnreachableError);
  await expect(failing).rejects.toThrow("Сервер не отвечает");
});
