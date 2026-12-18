import { createFileRoute } from "@tanstack/react-router";
import { MethodSteps } from "../features/about/MethodSteps";
import { EvaluationReport } from "../features/testset/EvaluationReport";
import { PageHeader } from "../ui/PageHeader";

export const Route = createFileRoute("/check")({ component: CheckPage });

/** How well the search did on photos it had never seen, then how it works. */
function CheckPage() {
  return (
    <>
      <PageHeader title="Насколько точно работает поиск">
        Программу проверили на фото из отзывов Wildberries, которых она не
        видела при настройке. Для каждого фото известно, какой товар получил
        покупатель, поэтому каждый ответ можно сверить.
      </PageHeader>
      <EvaluationReport />
      <MethodSteps />
    </>
  );
}
