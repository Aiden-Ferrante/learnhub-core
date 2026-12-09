"use client"

import "katex/dist/katex.min.css"
import ReactMarkdown from "react-markdown"
import remarkMath from "remark-math"
import rehypeKatex from "rehype-katex"

import type React from "react"
import { useState } from "react"
import { Button } from "@/kit/ui/button"
import { cn } from "@/kit/lib/utils"
import { Note, Sheet } from "@/kit/study"
import { MarkdownReader } from "@/surfaces/reading"
import type { Pack, Step } from "@/gateways/api/packs"

/** Small pieces every pack tab shares: the prose renderer, the section citation, the
 *  build notice and the step-by-step walk. */

export const cite = (key: string) => `§ ${key.replace(/^toc:/, "")}`

const CODE_LINE = /^\s|[=()[\]{}:#]|^(print|for|if|elif|else|while|def|class|import|from|try|except|finally|return|del|pass|with|raise|assert)\b/

/** A stem's program, kept as a program. Book problems store "question, blank line, code";
 *  markdown would join the code's lines into one, so a trailing block whose every line reads
 *  as code is fenced. */
export function fenceTrailingCode(text: string): string {
  const cut = text.search(/\n\s*\n/)
  if (cut < 0 || text.includes("```")) return text
  const rest = text.slice(cut).replace(/^\s*\n/, "")
  const lines = rest.split("\n").filter((l) => l.trim())
  if (lines.length === 0 || rest.includes("![") || !lines.every((l) => CODE_LINE.test(l))) return text
  return `${text.slice(0, cut)}\n\n\`\`\`python\n${rest.replace(/\s+$/, "")}\n\`\`\``
}

// Malformed `$…$` degrades to plain text in the current colour, never a red KaTeX error.
const KATEX = { throwOnError: false, strict: false, errorColor: "currentColor" } as const

/** Short question text — a choice, an explanation, a rubric, a worked step — with its `$…$`
 *  math rendered (human, 2026-12-08: math must display correctly). Inherits the parent's size
 *  and colour; line breaks are kept. Stems use Prose. */
export function MathText({ text, className }: { text: string; className?: string }) {
  return (
    <span className={cn("math-text break-words [&_code]:font-mono", className)}>
      <ReactMarkdown
        remarkPlugins={[remarkMath]}
        rehypePlugins={[[rehypeKatex, KATEX]]}
        components={{ p: ({ children }) => <span className="[&+span]:mt-1 [&+span]:block">{children}</span> }}
      >
        {text.replace(/\n/g, "  \n")}
      </ReactMarkdown>
    </span>
  )
}

export function Prose({ text }: { text: string }) {
  return <MarkdownReader content={fenceTrailingCode(text)} proseSize="sm" className="mx-0 max-w-none text-left" />
}

/** "3 of 5 chapters ready", plus why any chapter failed. Hidden once every chapter built. */
export function BuildNotice({ pack }: { pack: Pack }) {
  const ready = pack.units.filter((u) => u.status === "ready").length
  const failed = pack.units.filter((u) => u.status === "failed")
  if (ready === pack.units.length) return null
  return (
    <Note tone={failed.length > 0 ? "warn" : "info"}>
      {ready} of {pack.units.length} chapters ready. Finished chapters open now.
      {failed.map((u) => (
        <div key={u.key}>{u.title} failed: {u.receipt?.error}</div>
      ))}
    </Note>
  )
}

/** Reveal one step at a time: the Exam Generator's Learn mode. */
export function Walk({ steps }: { steps: Step[] }) {
  const [open, setOpen] = useState(0)
  return (
    <ol className="flex flex-col gap-2">
      {steps.slice(0, open + 1).map((s, i) => (
        <li key={i} className="rounded-md border p-2 text-sm">
          <div className="font-medium">Step {i + 1}. <MathText text={s.ask} /></div>
          {i < open && s.show && <div className="mt-1 text-xs text-ink-accent"><MathText text={s.show} /></div>}
        </li>
      ))}
      <li>
        {open < steps.length ? (
          <Button variant="outline" size="sm" onClick={() => setOpen(open + 1)}>Reveal step</Button>
        ) : (
          <span className="text-xs text-muted-foreground">All steps shown.</span>
        )}
      </li>
    </ol>
  )
}

/** A plain one-line empty message inside a sheet (a tab with nothing to show yet). */
export function EmptySheet({ children }: { children: React.ReactNode }) {
  return (
    <Sheet>
      <p className="text-sm text-muted-foreground">{children}</p>
    </Sheet>
  )
}

/** The 48rem reading column inside a pack page, for everything but the exam booklet. */
export function Column({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto flex w-full max-w-3xl flex-col gap-4">{children}</div>
}
