import { createFileRoute } from "@tanstack/react-router";
import { AnswerKinds } from "../features/pipeline/AnswerKinds";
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
        настройке.
      </PageHeader>
      <PipelineOverview />
      <Walkthrough />
      <AnswerKinds />
    </>
  );
}
