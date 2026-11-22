"use client"

/** Pieces every Calendar view shares: the load meter, a planned item's row, the dialog that
 *  plans reading or new concepts on a day, and the exam countdown chips. */

import Link from "next/link"
import { useMemo, useRef, useState } from "react"
import { BookOpen, CalendarDays, Check, Layers, X } from "lucide-react"
import { Button } from "@/kit/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/kit/ui/dialog"
import { Input } from "@/kit/ui/input"
import { Label } from "@/kit/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/kit/ui/select"
import { cn } from "@/kit/lib/utils"
import { chapterHref } from "@/kit/lib/scope-url"
import { coverColor, useChapterList, type Course } from "@/surfaces/library"
import { daysBetween, label, NEW_MIN, todayIso, type CalendarState, type PlanItem, type PlanKind } from "@/surfaces/calendar/calendar-model"

export function Meter({ minutes, budget, className }: { minutes: number; budget: number; className?: string }) {
  const pct = budget > 0 ? Math.min(100, Math.round((minutes / budget) * 100)) : 0
  return (
    <span className={cn("block h-1 overflow-hidden rounded-full bg-muted", className)} aria-hidden>
      <span className={cn("block h-full rounded-full", minutes > budget ? "bg-status-due" : "bg-foreground/40")} style={{ width: `${pct}%` }} />
    </span>
  )
}

export const CourseDot = ({ title, className }: { title: string; className?: string }) => (
  <span aria-hidden className={cn("inline-block h-2 w-2 shrink-0 rounded-full", className)} style={{ background: coverColor(title) }} />
)

export function planHref(p: PlanItem): string {
  return p.kind === "read" ? chapterHref(p.courseId, p.scope) : `/courses/${p.courseId}/chapters/${encodeURIComponent(p.scope)}/learn`
}

/** One planned item: what, how long, Start, done, move to another day, remove. */
export function PlanRow({
  p,
  course,
  onToggle,
  onMove,
  onRemove,
  compact,
}: {
  p: PlanItem
  course?: Course
  onToggle: () => void
  onMove: (date: string) => void
  onRemove: () => void
  compact?: boolean
}) {
  const Icon = p.kind === "read" ? BookOpen : Layers
  const picker = useRef<HTMLInputElement>(null)
  return (
    <div className={cn("group flex items-start gap-2 rounded-lg border border-border bg-background/40 px-2.5 py-2", p.done && "opacity-60")}>
      <button
        type="button"
        aria-pressed={!!p.done}
        aria-label={p.done ? `Mark "${p.label}" not done` : `Mark "${p.label}" done`}
        onClick={onToggle}
        className={cn("mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded border", p.done ? "border-status-mastered bg-status-mastered text-background" : "border-muted-foreground/50")}
      >
        {p.done && <Check className="h-3 w-3" />}
      </button>
      <div className="min-w-0 flex-1">
        <Link href={planHref(p)} title={p.label} className={cn("line-clamp-3 text-meta font-medium leading-snug hover:underline", p.done && "line-through")}>
          <Icon className="mr-1 inline h-3.5 w-3.5 -translate-y-px text-muted-foreground" />
          {p.label}
        </Link>
        <p className="flex items-center gap-1.5 text-micro text-muted-foreground" title={course?.title}>
          {course && <CourseDot title={course.title} />}
          {!compact && <span className="truncate">{course?.title ?? "Course removed"}</span>}
          <span className="shrink-0">{compact ? "" : "· "}{p.minutes} min{p.kind === "new" && !compact ? ` · ~${Math.round(p.minutes / NEW_MIN)} concepts` : ""}</span>
        </p>
      </div>
      <div className="flex shrink-0 flex-col items-center gap-0.5">
        <button type="button" aria-label={`Remove "${p.label}"`} onClick={onRemove} className="grid h-6 w-6 place-items-center rounded text-muted-foreground opacity-60 hover:bg-muted hover:text-foreground group-hover:opacity-100">
          <X className="h-3.5 w-3.5" />
        </button>
        <span className="relative">
          <button
            type="button"
            aria-label={`Move "${p.label}" to another day`}
            title="Move to another day"
            onClick={() => picker.current?.showPicker?.()}
            className="grid h-6 w-6 place-items-center rounded text-muted-foreground opacity-60 hover:bg-muted hover:text-foreground group-hover:opacity-100"
          >
            <CalendarDays className="h-3.5 w-3.5" />
          </button>
          <input
            ref={picker}
            type="date"
            tabIndex={-1}
            aria-hidden
            value={p.date}
            onChange={(e) => e.target.value && onMove(e.target.value)}
            className="pointer-events-none absolute bottom-0 right-0 h-0 w-0 opacity-0 [color-scheme:dark]"
          />
        </span>
      </div>
    </div>
  )
}

/** Plan reading or new concepts for a course chapter on a day. */
export function AddPlanDialog({
  date,
  courses,
  onClose,
  onAdd,
}: {
  /** null = closed. */
  date: string | null
  courses: Course[]
  onClose: () => void
  onAdd: (p: Omit<PlanItem, "id">) => void
}) {
  return (
    <Dialog open={date !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">{date && <AddPlanForm key={date} date={date} courses={courses} onClose={onClose} onAdd={onAdd} />}</DialogContent>
    </Dialog>
  )
}

function AddPlanForm({ date, courses, onClose, onAdd }: { date: string; courses: Course[]; onClose: () => void; onAdd: (p: Omit<PlanItem, "id">) => void }) {
  const ready = useMemo(() => courses.filter((c) => c.status === "ready" && c.learnDocId), [courses])
  const [courseId, setCourseId] = useState(ready[0]?.id ?? "")
  const course = ready.find((c) => c.id === courseId)
  const { chapters } = useChapterList(course?.learnDocId, EMPTY)
  const [chapter, setChapter] = useState("")
  const ch = chapters.find((c) => c.key === chapter) ?? chapters[0]
  const [kind, setKind] = useState<PlanKind>("read")
  const [minutes, setMinutes] = useState("20")
  const [day, setDay] = useState(date)
  const name = ch ? `${ch.label ? `Ch ${ch.label} · ` : ""}${ch.title}` : ""
  return (
    <>
      <DialogHeader>
        <DialogTitle>Plan study</DialogTitle>
        <DialogDescription>Reading or new concepts for one chapter, on one day.</DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-3 py-1">
        <div className="space-y-1.5">
          <Label>Course</Label>
          <Select value={courseId} onValueChange={(v) => { setCourseId(v); setChapter("") }}>
            <SelectTrigger><SelectValue placeholder="Pick a course" /></SelectTrigger>
            <SelectContent>{ready.map((c) => <SelectItem key={c.id} value={c.id}>{c.title}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label>Chapter</Label>
          <Select value={ch?.key ?? ""} onValueChange={setChapter} disabled={!chapters.length}>
            <SelectTrigger><SelectValue placeholder={course ? "Loading chapters…" : "Pick a course first"} /></SelectTrigger>
            <SelectContent>{chapters.map((c) => <SelectItem key={c.key} value={c.key}>{c.label ? `${c.label} · ` : ""}{c.title}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <div className="grid grid-cols-3 gap-2">
          <div className="space-y-1.5">
            <Label>What</Label>
            <Select value={kind} onValueChange={(v) => setKind(v as PlanKind)}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="read">Read</SelectItem>
                <SelectItem value="new">Learn concepts</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="plan-min">Minutes</Label>
            <Input id="plan-min" type="number" min={5} max={240} value={minutes} onChange={(e) => setMinutes(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="plan-day">Day</Label>
            <Input id="plan-day" type="date" value={day} onChange={(e) => setDay(e.target.value)} className="[color-scheme:dark]" />
          </div>
        </div>
      </div>
      <DialogFooter>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button
          disabled={!course || !ch || !day}
          onClick={() =>
            course && ch && onAdd({ date: day, kind, courseId: course.id, scope: ch.key, label: `${kind === "read" ? "Read" : "Learn"} ${name}`, minutes: Math.max(5, Math.min(240, Number(minutes) || 20)) })
          }
        >
          Add to {label(day, { weekday: "short", month: "short", day: "numeric" })}
        </Button>
      </DialogFooter>
    </>
  )
}
const EMPTY: never[] = []

/** Upcoming exams as countdown chips, with remove. */
export function ExamChips({ state, byId, onRemove }: { state: CalendarState; byId: Map<string, Course>; onRemove: (id: string) => void }) {
  const today = todayIso()
  const upcoming = state.exams.filter((x) => x.date >= today).sort((a, b) => a.date.localeCompare(b.date))
  if (!upcoming.length) return null
  return (
    <div className="flex flex-wrap gap-2">
      {upcoming.map((x) => {
        const c = byId.get(x.courseId)
        const n = daysBetween(today, x.date)
        return (
          <span key={x.id} className="group flex max-w-full min-w-0 flex-wrap items-center gap-x-2 rounded-2xl border border-status-fading/40 bg-status-fading/10 py-1 pl-3 pr-1 text-meta">
            <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-status-fading" />
            <span className="min-w-0 max-w-[40ch] truncate">{c?.title ?? "Course"} exam</span>
            <span className="text-muted-foreground">· {label(x.date, { weekday: "short", month: "short", day: "numeric" })} · {n === 0 ? "today" : n === 1 ? "tomorrow" : `${n} days`}</span>
            <button type="button" aria-label={`Remove the ${c?.title ?? ""} exam and its plan`} onClick={() => onRemove(x.id)} className="grid h-5 w-5 place-items-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground">
              <X className="h-3 w-3" />
            </button>
          </span>
        )
      })}
    </div>
  )
}
