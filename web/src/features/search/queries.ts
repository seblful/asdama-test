import { mutationOptions } from "@tanstack/react-query";
import type { SearchAnswer } from "../../api/client";
import { searchPhoto } from "../../api/client";
import { SearchPhotoResponse } from "../../api/schemas.zod";
import { parseReply } from "../../lib/reach";

/** Search the test base for the toy in a photo the user chose. */
export async function searchUpload(photo: File): Promise<SearchAnswer> {
  const response = await searchPhoto({ photo });
  if (response.status === 200) {
    return parseReply(SearchPhotoResponse, response.data);
  }
  if (response.status === 413) {
    throw new Error(
      "Фото слишком большое. Подойдёт файл до 20 МБ и до 50 мегапикселей.",
    );
  }
  if (response.status === 415) {
    throw new Error(
      "Не получилось открыть файл как фото. Подойдёт JPG, PNG или WebP.",
    );
  }
  throw new Error(`Поиск не удался: HTTP ${response.status}`);
}

/**
 * The search of an uploaded photo, as a mutation. It never retries on its own:
 * each try runs the models and asks Gemini again, so trying again is the user's call.
 */
export const uploadSearchMutation = mutationOptions({
  mutationKey: ["search"],
  mutationFn: searchUpload,
  retry: false,
});
