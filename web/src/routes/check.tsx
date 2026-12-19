import { createFileRoute, Link } from "@tanstack/react-router";
import { EvaluationReport } from "../features/testset/EvaluationReport";
import { PageHeader } from "../ui/PageHeader";

export const Route = createFileRoute("/check")({ component: CheckPage });

/** How well the search did on photos it had never seen. */
function CheckPage() {
  return (
    <>
      <PageHeader title="Насколько точно работает поиск">
        Программу проверили на фото из отзывов Wildberries, которых она не
        видела при настройке. Для каждого фото известно, какой товар получил
        покупатель, поэтому каждый ответ можно сверить. Как программа приходит к
        ответу —{" "}
        <Link
          to="/how"
          className="font-medium text-zinc-900 underline decoration-zinc-300 underline-offset-4 hover:decoration-zinc-900"
        >
          на странице «Как работает»
        </Link>
        .
      </PageHeader>
      <EvaluationReport />
    </>
  );
}
