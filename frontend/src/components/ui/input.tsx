import * as React from "react"
import { cn } from "cn"

const fieldStyle =
  "h-9 w-full min-w-0 rounded-lg border border-input bg-card px-3 py-1 text-sm transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/25 disabled:pointer-events-none disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 dark:bg-background dark:aria-invalid:ring-destructive/40 pointer-coarse:h-11 pointer-coarse:text-base"

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(fieldStyle, className)}
      {...props}
    />
  )
}

// o `<select>` do navegador, com a aparência dos campos; ele já recua o texto em 4 px
function NativeSelect({ className, ...props }: React.ComponentProps<"select">) {
  return (
    <select
      data-slot="native-select"
      className={cn(fieldStyle, "px-2", className)}
      {...props}
    />
  )
}

export { Input, NativeSelect }
