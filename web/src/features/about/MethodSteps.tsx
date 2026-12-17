const STEPS = [
  {
    title: "Найти игрушку на фото",
    text: "Детектор Grounding DINO по запросу «a toy» выделяет игрушку: покупатели снимают её в руке, в пакете, на полке.",
  },
  {
    title: "Сравнить с карточками",
    text: "SigLIP 2 переводит всё фото и каждую найденную игрушку в векторы и сравнивает их с каждым фото карточек базы.",
  },
  {
    title: "Принять решение",
    text: "Поправка CSLS и два порога: достаточно ли карточка похожа и насколько опережает вторую. Отсюда три ответа.",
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
