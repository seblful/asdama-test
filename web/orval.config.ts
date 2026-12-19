import { defineConfig } from "orval";

// Two files from one schema: the client to call the API with, and zod schemas the
// features parse each reply with, so a changed response model fails where it lands.
export default defineConfig({
  client: {
    input: "src/api/openapi.json",
    output: {
      target: "src/api/client.ts",
      client: "fetch",
      // Calls go through reach, which tells an unreachable server from a failing one.
      override: { mutator: { path: "src/lib/reach.ts", name: "reach" } },
    },
  },
  schemas: {
    input: "src/api/openapi.json",
    output: { target: "src/api/schemas.zod.ts", client: "zod" },
  },
});
