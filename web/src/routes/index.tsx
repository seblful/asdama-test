import { createFileRoute } from "@tanstack/react-router";
import type { Outcome } from "../api/client";
import { PhotoSearch } from "../features/search/PhotoSearch";
import { OUTCOMES } from "../features/testset/outcomes";
import { PageHeader } from "../ui/PageHeader";

interface SearchParams {
  photo?: string;
  answers?: Outcome;
}

/** Whether a value from the URL names an outcome. */
function isOutcome(value: unknown): value is Outcome {
  return typeof value === "string" && Object.hasOwn(OUTCOMES, value);
}

export const Route = createFileRoute("/")({
  validateSearch: (search: Record<string, unknown>): SearchParams => ({
    ...(typeof search.photo === "string" ? { photo: search.photo } : {}),
    ...(isOutcome(search.answers) ? { answers: search.answers } : {}),
  }),
  component: SearchPage,
});

/** The home page: search for a toy by its photo. */
function SearchPage() {
  const { photo, answers } = Route.useSearch();
  const navigate = Route.useNavigate();
  return (
    <div className="mx-auto max-w-[53rem] space-y-10">
      <PageHeader title="Поиск игрушки по фото">
        Загрузите фото игрушки — программа найдёт её карточку на Wildberries:
        точное название, артикул и ссылку. Если игрушек на фото несколько, ищет
        каждую.
      </PageHeader>
      <PhotoSearch
        photoId={photo}
        answers={answers}
        onPhotoChange={(id) =>
          navigate({
            search: (previous) => ({
              ...(previous.answers ? { answers: previous.answers } : {}),
              ...(id === undefined ? {} : { photo: id }),
            }),
            resetScroll: false,
          })
        }
      />
    </div>
  );
}
