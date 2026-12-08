import * as React from "react";
import { cn } from "@/lib/utils";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(({ className, ...props }, ref) => (
  <input ref={ref} className={cn("flex min-h-11 w-full rounded-xl border bg-background/70 px-3 py-2 text-sm placeholder:text-muted-foreground disabled:opacity-50", className)} {...props} />
));
Input.displayName = "Input";

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(({ className, children, ...props }, ref) => (
  <select ref={ref} className={cn("flex min-h-11 w-full rounded-xl border bg-background/70 px-3 py-2 text-sm", className)} {...props}>{children}</select>
));
Select.displayName = "Select";

export const Textarea = React.forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(({ className, ...props }, ref) => (
  <textarea ref={ref} className={cn("flex min-h-24 w-full resize-y rounded-xl border bg-background/70 px-3 py-2 text-sm placeholder:text-muted-foreground", className)} {...props} />
));
Textarea.displayName = "Textarea";
