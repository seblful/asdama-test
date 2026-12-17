import { createFileRoute } from "@tanstack/react-router";
import { MethodSteps } from "../features/about/MethodSteps";
import { EvaluationReport } from "../features/testset/EvaluationReport";
import { PageHeader } from "../ui/PageHeader";

export const Route = createFileRoute("/check")({ component: CheckPage });

/** How the search works and how well it did on photos it had never seen. */
function CheckPage() {
  return (
    <>
      <PageHeader title="Проверка на фото покупателей">
        Как устроен поиск и как он справился с фото из отзывов, которые не
        участвовали в настройке. Для каждого фото известно, какой товар получил
        покупатель, поэтому каждый ответ можно проверить.
      </PageHeader>
      <MethodSteps />
      <EvaluationReport />
    </>
  );
}
