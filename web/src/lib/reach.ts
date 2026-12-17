/** The API did not answer at all: it is down, or the dev server cannot reach it. */
export class ApiUnreachableError extends Error {
  constructor(cause: unknown) {
    super("Сервер не отвечает. Запущен ли asdama-test serve?", { cause });
    this.name = "ApiUnreachableError";
  }
}

/**
 * Call the API, turning a network failure, or a reply that is not the API's JSON,
 * into a message a person can act on.
 */
export async function reach<T>(request: () => Promise<T>): Promise<T> {
  try {
    return await request();
  } catch (error) {
    throw new ApiUnreachableError(error);
  }
}
