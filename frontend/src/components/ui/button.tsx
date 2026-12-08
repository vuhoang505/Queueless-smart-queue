import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { LoaderCircle } from "lucide-react";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-xl px-4 text-sm font-semibold transition-colors disabled:pointer-events-none disabled:opacity-50",
  { variants: {
    variant: {
      default: "bg-primary text-primary-foreground shadow-lg shadow-indigo-500/20 hover:brightness-110",
      secondary: "bg-muted text-foreground hover:bg-muted/70",
      outline: "border bg-background/60 hover:bg-muted",
      ghost: "hover:bg-muted",
      destructive: "bg-destructive text-destructive-foreground hover:brightness-110",
    },
    size: { sm: "min-h-8 px-3 text-xs", default: "min-h-10 px-4", lg: "min-h-12 px-6 text-base", icon: "size-10 p-0" },
  }, defaultVariants: { variant: "default", size: "default" } },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> { asChild?: boolean; loading?: boolean }
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild, loading, children, disabled, ...props }, ref) => {
  const Component = asChild ? Slot : "button";
  return <Component className={cn(buttonVariants({ variant, size }), className)} ref={ref} disabled={disabled || loading} {...props}>{loading && <LoaderCircle className="size-4 animate-spin" aria-hidden />}{children}</Component>;
});
Button.displayName = "Button";
export { buttonVariants };
