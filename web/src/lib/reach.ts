import type { ZodType } from "zod";

/** The API did not answer at all: it is down, or the proxy in front cannot reach it. */
export class ApiUnreachableError extends Error {
  constructor(cause: unknown) {
    super("Сервер не отвечает. Запущен ли asdama-test serve?", { cause });
    this.name = "ApiUnreachableError";
  }
}

/** The API answered, but failed on its side with a 5xx status. */
export class ApiServerError extends Error {
  readonly status: number;

  constructor(status: number) {
    super(`Ошибка на сервере: HTTP ${status}. Попробуйте ещё раз.`);
    this.name = "ApiServerError";
    this.status = status;
  }
}

/** The API answered with a body that does not match the schema it promises. */
export class ApiContractError extends Error {
  constructor(cause: unknown) {
    super(
      "Ответ сервера не совпадает со схемой API: обновите страницу или клиент.",
      { cause },
    );
    this.name = "ApiContractError";
  }
}

// What a proxy in front of the API answers when the API itself is not there: Vite's
// dev server answers 502 when nothing listens on the API's port.
const GATEWAY_FAILURES = new Set([502, 504]);

/**
 * Call the API, as every function of the generated client does: a network failure
 * becomes ApiUnreachableError and a 5xx ApiServerError, while any other status
 * comes back with its body for the caller to handle and parse.
 */
export async function reach<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (error) {
    throw new ApiUnreachableError(error);
  }
  if (GATEWAY_FAILURES.has(response.status)) {
    throw new ApiUnreachableError(new Error(`HTTP ${response.status}`));
  }
  if (response.status >= 500) {
    throw new ApiServerError(response.status);
  }
  const reply = {
    data: await readBody(response),
    status: response.status,
    headers: response.headers,
  };
  // The client's types name the body each status promises; the features check
  // that promise with the zod schemas before reading it.
  return reply as T;
}

/** Return a reply's JSON body; null when it has none or it is not JSON. */
async function readBody(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) {
    return null;
  }
  try {
    return JSON.parse(text);
  } catch {
    // A proxy's own error page, say; the status alone tells the caller enough.
    return null;
  }
}

/**
 * Parse a reply's body with the zod schema generated for it, so a response model
 * that changed fails here, where the data enters the app, not deep in a component.
 */
export function parseReply<T>(schema: ZodType<T>, data: unknown): T {
  const parsed = schema.safeParse(data);
  if (!parsed.success) {
    throw new ApiContractError(parsed.error);
  }
  return parsed.data;
}
