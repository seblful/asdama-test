import { createFileRoute, Link } from "@tanstack/react-router";
import { PipelineOverview } from "../features/pipeline/PipelineOverview";
import { Walkthrough } from "../features/pipeline/Walkthrough";
import { PageHeader } from "../ui/PageHeader";

export const Route = createFileRoute("/how")({ component: HowPage });

/** How the search gets from a buyer's photo to a card, step by step. */
function HowPage() {
  return (
    <>
      <PageHeader title="Как работает поиск">
        Четыре шага от фото покупателя до карточки товара. Цифры — из проверки
        на фото из отзывов Wildberries, которых программа не видела при
        настройке; итог проверки —{" "}
        <Link
          to="/check"
          className="font-medium text-zinc-900 underline decoration-zinc-300 underline-offset-4 hover:decoration-zinc-900"
        >
          на странице «Точность»
        </Link>
        .
      </PageHeader>
      <PipelineOverview />
      <Walkthrough />
    </>
  );
}
