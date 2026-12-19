import { queryOptions } from "@tanstack/react-query";
import { listCards } from "../../api/client";
import { ListCardsResponse } from "../../api/schemas.zod";
import { parseReply } from "../../lib/reach";

/** The cards of the test base, as `GET /api/cards` lists them. */
export const cardsQuery = queryOptions({
  queryKey: ["cards"],
  queryFn: async () => {
    // The generated client resolves on every status below 500, so one is checked here.
    const { data, status } = await listCards();
    if (status !== 200) {
      throw new Error(`Не удалось загрузить карточки: HTTP ${status}`);
    }
    return parseReply(ListCardsResponse, data);
  },
});
