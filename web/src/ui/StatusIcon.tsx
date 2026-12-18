import { IconApprox, IconCheck, IconMinus, IconNone, IconX } from "./icons";

/** What an answer means: right, half right, a miss, wrong, or nothing to report. */
export type Tone = "good" | "warning" | "serious" | "critical" | "neutral";

const TONES = {
  good: { fill: "bg-good text-white", Icon: IconCheck },
  warning: { fill: "bg-warning text-zinc-950", Icon: IconApprox },
  serious: { fill: "bg-serious text-white", Icon: IconMinus },
  critical: { fill: "bg-critical text-white", Icon: IconX },
  neutral: { fill: "bg-zinc-200 text-zinc-600", Icon: IconNone },
} as const;

const SIZES = {
  sm: { box: "size-4", icon: "size-2.5" },
  md: { box: "size-6", icon: "size-3.5" },
  lg: { box: "size-10", icon: "size-5" },
  xl: { box: "size-14", icon: "size-7" },
} as const;

/** A status colour always paired with its own shape, so colour never speaks alone. */
export function StatusIcon({
  tone,
  size = "md",
}: {
  tone: Tone;
  size?: keyof typeof SIZES;
}) {
  const { fill, Icon } = TONES[tone];
  const { box, icon } = SIZES[size];
  return (
    <span
      data-tone={tone}
      className={`inline-grid shrink-0 place-items-center rounded-full ${fill} ${box}`}
    >
      <Icon className={icon} />
    </span>
  );
}
