import { useState } from "react";
import type { EvaluationSummary } from "../../api/client";
import { IconArrowRight, IconCheck } from "../../ui/icons";
import { StageExample } from "./StageExample";
import { STAGES, type StageKey, stageMetrics } from "./stages";

/** A small drawing of what a step does, so the flow reads at a glance. */
function StageGlyph({ stage }: { stage: StageKey }) {
  if (stage === "detect") {
    return (
      <div className="relative h-14 w-12 rounded-lg bg-zinc-200">
        <div className="absolute inset-x-2 top-3 bottom-2 rounded-md border-2 border-dashed border-zinc-900" />
      </div>
    );
  }
  if (stage === "answer") {
    return (
      <div className="grid h-14 w-12 place-items-center rounded-lg bg-good text-white">
        <IconCheck className="size-6" />
      </div>
    );
  }
  const widths = ["w-12", "w-9", "w-6"];
  return (
    <div className="flex h-14 flex-col justify-center gap-1.5">
      {widths.map((width, index) => (
        <div
          key={width}
          className={`h-2.5 rounded-full ${width} ${
            stage === "verify" && index === 0 ? "bg-good" : "bg-zinc-300"
          }`}
        />
      ))}
    </div>
  );
}

/**
 * The search as four steps from a buyer's photo to a card, each with a drawing,
 * plain words, the technique behind it and, once the evaluation ran, how well it
 * does its part. A step clicked shows what it made of a real buyer's photo.
 */
export function PipelineFlow({
  totals,
}: {
  totals?: EvaluationSummary | null;
}) {
  const metrics = totals ? stageMetrics(totals) : undefined;
  const [open, setOpen] = useState<StageKey>();
  const shown = STAGES.find((stage) => stage.key === open);
  return (
    <section aria-labelledby="pipeline" className="space-y-4">
      <div className="space-y-1">
        <h2 id="pipeline" className="text-xl font-semibold tracking-tight">
          Четыре шага от фото до карточки
        </h2>
        <p className="text-zinc-500">
          Нажмите на шаг, чтобы увидеть его на настоящем фото покупателя.
        </p>
      </div>
      <ol className="grid gap-3 lg:grid-cols-[1fr_auto_1fr_auto_1fr_auto_1fr]">
        {STAGES.map((stage, index) => (
          <li key={stage.key} className="contents">
            {index > 0 ? (
              <span
                aria-hidden="true"
                className="grid place-items-center text-zinc-400"
              >
                <IconArrowRight className="size-5 rotate-90 lg:rotate-0" />
              </span>
            ) : null}
            <article
              className={`relative flex flex-col rounded-3xl bg-white p-5 transition hover:shadow-lg hover:shadow-zinc-200/70 ${
                open === stage.key
                  ? "ring-2 ring-zinc-900"
                  : "ring-1 ring-zinc-200 hover:ring-zinc-300"
              }`}
            >
              {/* The whole card is the button, so a tap anywhere on it opens the step. */}
              <button
                type="button"
                aria-expanded={open === stage.key}
                aria-controls={open === stage.key ? "stage-example" : undefined}
                aria-label={`Шаг ${index + 1}: ${stage.title} — показать на фото`}
                onClick={() =>
                  setOpen(open === stage.key ? undefined : stage.key)
                }
                className="absolute inset-0 z-10 cursor-pointer rounded-3xl"
              />
              <div className="flex items-start justify-between gap-3">
                <span className="grid size-8 place-items-center rounded-full bg-zinc-900 text-sm font-semibold text-white">
                  {index + 1}
                </span>
                <StageGlyph stage={stage.key} />
              </div>
              <h3 className="mt-3 font-semibold">{stage.title}</h3>
              <p className="mt-1 text-sm text-pretty text-zinc-500">
                {stage.text}
              </p>
              {metrics?.[stage.key].map((metric) => (
                <p key={metric.label} className="mt-3">
                  <span className="block text-2xl font-semibold tracking-tight">
                    {metric.value}
                  </span>
                  <span className="block text-xs text-pretty text-zinc-500">
                    {metric.label}
                  </span>
                </p>
              ))}
              <p className="mt-auto pt-4 text-xs text-zinc-400">{stage.tech}</p>
            </article>
          </li>
        ))}
      </ol>
      {shown ? <StageExample stage={shown} id="stage-example" /> : null}
    </section>
  );
}
