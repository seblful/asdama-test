import { queryOptions } from "@tanstack/react-query";
import {
  listReviewPhotos,
  readSummary,
  searchReviewPhoto,
} from "../../api/client";
import {
  ListReviewPhotosResponse,
  ReadSummaryResponse,
  SearchReviewPhotoResponse,
} from "../../api/schemas.zod";
import { parseReply } from "../../lib/reach";

/** The held-out review photos, each with the card its buyer received. */
export const reviewPhotosQuery = queryOptions({
  queryKey: ["testset"],
  queryFn: async () => {
    const { data, status } = await listReviewPhotos();
    if (status !== 200) {
      throw new Error(`Не удалось загрузить фото из отзывов: HTTP ${status}`);
    }
    return parseReply(ListReviewPhotosResponse, data);
  },
});

/** The evaluation totals; null when the evaluation never ran. */
export const summaryQuery = queryOptions({
  queryKey: ["testset", "summary"],
  queryFn: async () => {
    const response = await readSummary();
    if (response.status === 200) {
      return parseReply(ReadSummaryResponse, response.data);
    }
    if (response.status === 404) {
      return null;
    }
    // The schema promises nothing else, but a proxy in between may answer anyway.
    throw new Error("Не удалось загрузить результаты проверки");
  },
});

/**
 * The answer to one held-out photo, judged against its buyer's card. A POST, but
 * one that always answers the same, so it is cached like a query. It never
 * retries on its own: each try runs the models and asks Gemini again.
 */
export function checkQuery(photoId: string) {
  return queryOptions({
    queryKey: ["testset", "check", photoId],
    retry: false,
    queryFn: async () => {
      const response = await searchReviewPhoto(photoId);
      if (response.status === 200) {
        return parseReply(SearchReviewPhotoResponse, response.data);
      }
      if (response.status === 404) {
        throw new Error("Такого фото нет среди тестовых.");
      }
      throw new Error(`Поиск не удался: HTTP ${response.status}`);
    },
  });
}
