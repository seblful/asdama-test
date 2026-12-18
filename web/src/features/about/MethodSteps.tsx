const STEPS = [
  {
    title: "Находит игрушки на фото",
    text: "Выделяет каждую игрушку: в руке, в пакете, на полке, среди других покупок.",
    tech: "YOLOE-26 s, дообученный на Ozon",
  },
  {
    title: "Сравнивает с карточками",
    text: "Сравнивает каждую игрушку с фото всех карточек базы. Модель дообучена на фото покупателей с Ozon, поэтому узнаёт игрушку и на любительском снимке.",
    tech: "SigLIP 2 so400m, дообученная на Ozon",
  },
  {
    title: "Перепроверяет лучшие",
    text: "Модель Gemini смотрит на фото рядом с тремя самыми похожими карточками и оценивает, насколько каждая — этот товар: замечает цвет, детали и позы, которыми различаются похожие игрушки.",
    tech: "Gemini decision 2 через Pydantic AI",
  },
  {
    title: "Решает, что ответить",
    text: "Модель уверена в одной карточке — это ответ. Колеблется между несколькими — показывает до трёх. Не уверена ни в одной — говорит «не найден», а упаковку или размытый кадр отличает от товара не из базы.",
    tech: "Пороги уверенности и проверка чёткости",
  },
] as const;

/** The search in four plain steps, each naming the technique behind it. */
export function MethodSteps() {
  return (
    <section aria-labelledby="method" className="space-y-4">
      <h2 id="method" className="text-xl font-semibold tracking-tight">
        Как это работает
      </h2>
      <ol className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {STEPS.map((step, index) => (
          <li
            key={step.title}
            className="flex flex-col rounded-3xl bg-white p-6 ring-1 ring-zinc-200"
          >
            <span className="grid size-8 place-items-center rounded-full bg-zinc-900 text-sm font-semibold text-white">
              {index + 1}
            </span>
            <h3 className="mt-4 font-semibold">{step.title}</h3>
            <p className="mt-1 text-sm text-pretty text-zinc-500">
              {step.text}
            </p>
            <p className="mt-auto pt-4 text-xs text-zinc-400">{step.tech}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
