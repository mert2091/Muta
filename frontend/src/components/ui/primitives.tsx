import * as React from "react";
import * as SwitchPrimitive from "@radix-ui/react-switch";
import * as SliderPrimitive from "@radix-ui/react-slider";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "../../lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-lg text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[var(--accent)] disabled:pointer-events-none disabled:opacity-45 cursor-pointer select-none",
  {
    variants: {
      variant: {
        primary:
          "bg-[var(--primary-bg)] text-[var(--primary-fg)] hover:opacity-92 shadow-sm",
        coral:
          "bg-[var(--accent)] text-[var(--accent-fg)] hover:bg-[var(--accent-hover)] font-semibold",
        subtle:
          "bg-[var(--surface-2)] text-[var(--text)] border border-[var(--border-strong)] hover:bg-[var(--surface-3)]",
        ghost:
          "bg-transparent text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]",
      },
      size: {
        sm: "h-8 px-3 text-[12px]",
        md: "h-9 px-3.5",
        icon: "h-8 w-8 p-0",
      },
    },
    defaultVariants: {
      variant: "subtle",
      size: "md",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export function Button({ className, variant, size, ...props }: ButtonProps) {
  return (
    <button className={cn(buttonVariants({ variant, size }), className)} {...props} />
  );
}

export function Switch({
  checked,
  onCheckedChange,
}: {
  checked: boolean;
  onCheckedChange: (v: boolean) => void;
}) {
  return (
    <SwitchPrimitive.Root
      checked={checked}
      onCheckedChange={onCheckedChange}
      className={cn(
        "relative inline-flex h-[22px] w-[40px] shrink-0 cursor-pointer items-center rounded-full border border-[var(--border-strong)] transition-colors",
        checked ? "bg-[var(--accent)]" : "bg-[var(--surface-3)]"
      )}
    >
      <SwitchPrimitive.Thumb
        className={cn(
          "block h-4 w-4 rounded-full bg-white shadow transition-transform",
          checked ? "translate-x-[20px]" : "translate-x-[2px]"
        )}
      />
    </SwitchPrimitive.Root>
  );
}

export function Slider({
  value,
  min,
  max,
  step = 1,
  onValueChange,
}: {
  value: number;
  min: number;
  max: number;
  step?: number;
  onValueChange: (v: number) => void;
}) {
  return (
    <SliderPrimitive.Root
      value={[value]}
      min={min}
      max={max}
      step={step}
      onValueChange={(vals) => onValueChange(vals[0])}
      className="relative flex w-full touch-none select-none items-center h-5"
    >
      <SliderPrimitive.Track className="relative h-[5px] w-full grow overflow-hidden rounded-full bg-[var(--surface-3)]">
        <SliderPrimitive.Range className="absolute h-full bg-[var(--accent)]" />
      </SliderPrimitive.Track>
      <SliderPrimitive.Thumb className="block h-4 w-4 rounded-full border-2 border-[var(--accent)] bg-white shadow cursor-pointer focus:outline-none" />
    </SliderPrimitive.Root>
  );
}

export function Kbd({ children, className }: { children: React.ReactNode; className?: string }) {
  return <span className={cn("kbd-cap", className)}>{children}</span>;
}

const EXT_COLORS: Record<string, string> = {
  pdf: "bg-[#ef4444]/15 text-[#f87171] border-[#ef4444]/25",
  png: "bg-[#ff6b35]/15 text-[#ff8a5b] border-[#ff6b35]/25",
  jpg: "bg-[#f59e0b]/15 text-[#fbbf24] border-[#f59e0b]/25",
  jpeg: "bg-[#f59e0b]/15 text-[#fbbf24] border-[#f59e0b]/25",
  webp: "bg-[#10b981]/15 text-[#34d399] border-[#10b981]/25",
  mp4: "bg-[#3b82f6]/15 text-[#60a5fa] border-[#3b82f6]/25",
  mov: "bg-[#3b82f6]/15 text-[#60a5fa] border-[#3b82f6]/25",
  mkv: "bg-[#3b82f6]/15 text-[#60a5fa] border-[#3b82f6]/25",
  mp3: "bg-[#06b6d4]/15 text-[#22d3ee] border-[#06b6d4]/25",
  wav: "bg-[#06b6d4]/15 text-[#22d3ee] border-[#06b6d4]/25",
  zip: "bg-[#a3e635]/15 text-[#bef264] border-[#a3e635]/25",
  "7z": "bg-[#a3e635]/15 text-[#bef264] border-[#a3e635]/25",
};

export function ExtBadge({ ext }: { ext: string }) {
  const k = ext.toLowerCase().replace(".", "");
  const cls = EXT_COLORS[k] ?? "bg-[var(--surface-2)] text-[var(--text-soft)] border-[var(--border-strong)]";
  return (
    <span
      className={cn(
        "inline-flex h-9 w-10 shrink-0 items-center justify-center rounded-lg border font-mono text-[10px] font-semibold uppercase tracking-wide",
        cls
      )}
    >
      {k || "FILE"}
    </span>
  );
}
