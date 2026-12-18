const STEPS = [
  {
    title: "Найти игрушки на фото",
    text: "Детектор Grounding DINO по запросу «a toy» находит игрушки: в руке, в пакете, на полке, среди других покупок.",
  },
  {
    title: "Сравнить с карточками",
    text: "SigLIP 2, дообученный на фото покупателей с Ozon, переводит фото и каждую игрушку в векторы и сравнивает их с фото карточек базы.",
  },
  {
    title: "Принять решение",
    text: "Поправка CSLS и два порога для каждой игрушки: достаточно ли карточка похожа и насколько опережает вторую. Каждая игрушка из базы получает свою карточку, а упаковку или размытый кадр программа отличает от товара не из базы.",
  },
] as const;

/** The search in three steps, for a reader who has not seen the code. */
export function MethodSteps() {
  return (
    <ol className="grid gap-4 md:grid-cols-3">
      {STEPS.map((step, index) => (
        <li
          key={step.title}
          className="rounded-3xl bg-white p-6 ring-1 ring-zinc-200"
        >
          <span className="grid size-8 place-items-center rounded-full bg-zinc-900 text-sm font-semibold text-white">
            {index + 1}
          </span>
          <h2 className="mt-4 font-semibold">{step.title}</h2>
          <p className="mt-1 text-sm text-pretty text-zinc-500">{step.text}</p>
        </li>
      ))}
    </ol>
  );
}
