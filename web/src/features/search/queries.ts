import type { SearchAnswer } from "../../api/client";
import { searchPhoto } from "../../api/client";
import { reach } from "../../lib/reach";

/** Search the test base for the toy in a photo the user chose. */
export async function searchUpload(photo: File): Promise<SearchAnswer> {
  const response = await reach(() => searchPhoto({ photo }));
  if (response.status === 200) {
    return response.data;
  }
  if (response.status === 415) {
    throw new Error(
      "Не получилось открыть файл как фото. Подойдёт JPG, PNG или WebP.",
    );
  }
  throw new Error(`Поиск не удался: HTTP ${response.status}`);
}
