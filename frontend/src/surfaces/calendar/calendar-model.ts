/** Calendar (v0.33.0, canvas "LearnHub — Calendar"): the pure model. No React, no fetching.
 *
 *  Three kinds of thing live on a day: REVIEWS (from the scheduler; you can work them early,
 *  never move them), PLANNED work (reading or new concepts, which you plan, or an exam plan
 *  fills in) and what you DID (study sessions). Saved in user settings `calendar`. */

export type PlanKind = "read" | "new"

export type PlanItem = {
  id: string
  /** Local calendar day, YYYY-MM-DD. */
  date: string
  kind: PlanKind
  courseId: string
  /** The chapter (or section) key it is about. */
  scope: string
  label: string
  minutes: number
  done?: boolean
  /** Set when an exam plan made it; removing the exam removes these. */
  examId?: string
}

export type Exam = {
  id: string
  courseId: string
  date: string
  /** Chapter keys the exam covers. */
  chapters: string[]
  minutesPerDay: number
}

export type CalendarState = {
  budgetMin: number
  newPerDay: number
  plans: PlanItem[]
  exams: Exam[]
}

export const DEFAULT_CALENDAR: CalendarState = { budgetMin: 45, newPerDay: 15, plans: [], exams: [] }

/** Minutes a review card takes, a new concept takes in Learn mode (pick + explain). */
export const REVIEW_MIN = 1.2
export const NEW_MIN = 1.5

export function normalizeCalendar(raw: unknown): CalendarState {
  const r = (raw && typeof raw === "object" ? raw : {}) as Partial<CalendarState>
  const num = (v: unknown, d: number, lo: number, hi: number) => (typeof v === "number" && v >= lo && v <= hi ? Math.round(v) : d)
  const isDate = (v: unknown): v is string => typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v)
  return {
    budgetMin: num(r.budgetMin, 45, 5, 600),
    newPerDay: num(r.newPerDay, 15, 0, 200),
    plans: (Array.isArray(r.plans) ? r.plans : []).filter(
      (p): p is PlanItem => !!p && typeof p.id === "string" && isDate(p.date) && (p.kind === "read" || p.kind === "new") && typeof p.courseId === "string",
    ),
    exams: (Array.isArray(r.exams) ? r.exams : []).filter(
      (x): x is Exam => !!x && typeof x.id === "string" && isDate(x.date) && typeof x.courseId === "string" && Array.isArray(x.chapters),
    ),
  }
}

// ---------------------------------------------------------------- dates (local)

const pad = (n: number) => String(n).padStart(2, "0")
export const iso = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
export const parse = (s: string) => {
  const [y, m, d] = s.split("-").map(Number)
  return new Date(y, m - 1, d)
}
export const addDays = (s: string, n: number) => {
  const d = parse(s)
  d.setDate(d.getDate() + n)
  return iso(d)
}
export const todayIso = () => iso(new Date())
export const daysBetween = (a: string, b: string) => Math.round((parse(b).getTime() - parse(a).getTime()) / 86400000)

/** Monday of the week holding `s`. */
export function weekStart(s: string): string {
  const d = parse(s)
  return addDays(s, -((d.getDay() + 6) % 7))
}

/** The Monday-first weeks covering the month of `s`. */
export function monthWeeks(s: string): string[][] {
  const d = parse(s)
  const first = iso(new Date(d.getFullYear(), d.getMonth(), 1))
  const last = iso(new Date(d.getFullYear(), d.getMonth() + 1, 0))
  const weeks: string[][] = []
  for (let w = weekStart(first); w <= last; w = addDays(w, 7)) weeks.push(Array.from({ length: 7 }, (_, i) => addDays(w, i)))
  return weeks
}

export const sameMonth = (a: string, b: string) => a.slice(0, 7) === b.slice(0, 7)

export function label(s: string, opts: Intl.DateTimeFormatOptions): string {
  return parse(s).toLocaleDateString(undefined, opts)
}

// ---------------------------------------------------------------- a day's load

export type DayLoad = { reviews: number; planned: number; newCount: number; minutes: number }

export function dayLoad(date: string, reviews: number, plans: PlanItem[]): DayLoad {
  const mine = plans.filter((p) => p.date === date)
  const planned = mine.filter((p) => p.kind === "read").reduce((n, p) => n + p.minutes, 0)
  const newItems = mine.filter((p) => p.kind === "new")
  const newMin = newItems.reduce((n, p) => n + p.minutes, 0)
  const newCount = newItems.reduce((n, p) => n + Math.round(p.minutes / NEW_MIN), 0)
  return { reviews, planned, newCount, minutes: Math.round(reviews * REVIEW_MIN + planned + newMin) }
}

// ---------------------------------------------------------------- edits

const rid = () => Math.random().toString(36).slice(2, 10)

export const addPlan = (s: CalendarState, p: Omit<PlanItem, "id">): CalendarState => ({ ...s, plans: [...s.plans, { ...p, id: rid() }] })
export const removePlan = (s: CalendarState, id: string): CalendarState => ({ ...s, plans: s.plans.filter((p) => p.id !== id) })
export const movePlan = (s: CalendarState, id: string, date: string): CalendarState => ({
  ...s,
  plans: s.plans.map((p) => (p.id === id ? { ...p, date } : p)),
})
export const togglePlan = (s: CalendarState, id: string): CalendarState => ({
  ...s,
  plans: s.plans.map((p) => (p.id === id ? { ...p, done: !p.done } : p)),
})
export const setBudget = (s: CalendarState, budgetMin: number, newPerDay: number): CalendarState => ({ ...s, budgetMin, newPerDay })
export const removeExam = (s: CalendarState, id: string): CalendarState => ({
  ...s,
  exams: s.exams.filter((x) => x.id !== id),
  plans: s.plans.filter((p) => p.examId !== id),
})

// ---------------------------------------------------------------- plan to an exam

export type ExamChapter = { key: string; title: string; label?: string; studied: number }

export type ExamPlan = {
  items: Omit<PlanItem, "id">[]
  /** Day the last reading lands on, or null when nothing needs reading. */
  lastRead: string | null
  /** Days left for review after the last reading, before the exam. */
  slack: number
  warning: string | null
  /** chapter key → the day it is read (or "read" when already studied). */
  when: Record<string, string>
}

/** Spread the exam's chapters that are not studied yet over the days from `from` to two days
 *  before the exam: each chapter is read one day and its concepts learned the next, at most
 *  `minutesPerDay` a day. Chapters at least half studied count as read. */
export function planExam(exam: Omit<Exam, "id">, chapters: ExamChapter[], from: string, examId: string): ExamPlan {
  const want = chapters.filter((c) => exam.chapters.includes(c.key))
  const todo = want.filter((c) => c.studied < 0.5)
  const when: Record<string, string> = {}
  for (const c of want) if (c.studied >= 0.5) when[c.key] = "read"
  const lastDay = addDays(exam.date, -2)
  const days = Math.max(0, daysBetween(from, lastDay) + 1)
  const items: Omit<PlanItem, "id">[] = []
  if (!todo.length) return { items, lastRead: null, slack: Math.max(0, daysBetween(from, exam.date)), warning: null, when }
  // Days per chapter: at least 1; if there are more chapters than days, several share a day.
  const per = days / todo.length
  const readMin = Math.max(10, Math.round(exam.minutesPerDay * 0.6))
  const newMin = Math.max(5, exam.minutesPerDay - readMin)
  todo.forEach((c, i) => {
    const day = addDays(from, Math.min(Math.max(0, days - 1), Math.floor(i * per)))
    const name = `${c.label ? `Ch ${c.label} · ` : ""}${c.title}`
    when[c.key] = day
    const share = per >= 1 ? 1 : per // several chapters a day split the minutes
    items.push({ date: day, kind: "read", courseId: exam.courseId, scope: c.key, label: `Read ${name}`, minutes: Math.round(readMin * share), examId })
    items.push({ date: addDays(day, per >= 2 ? 1 : 0), kind: "new", courseId: exam.courseId, scope: c.key, label: `Learn ${name}`, minutes: Math.round(newMin * share), examId })
  })
  const lastRead = items.filter((p) => p.kind === "read").reduce((m, p) => (p.date > m ? p.date : m), from)
  const slack = daysBetween(lastRead, exam.date)
  let warning: string | null = null
  if (days === 0) warning = "The exam is less than three days away: there is no room left to read. Review what you have."
  else if (per < 1) warning = `${todo.length} chapters in ${days} days: about ${Math.ceil(1 / per)} a day. Give it more minutes a day, or cover fewer chapters.`
  else if (slack < 3) warning = `The last chapter is read ${slack === 1 ? "the day" : `${slack} days`} before the exam, so its concepts get only one or two reviews.`
  return { items, lastRead, slack, warning, when }
}

export function addExam(s: CalendarState, exam: Omit<Exam, "id">, plan: (examId: string) => ExamPlan): CalendarState {
  const id = rid()
  const p = plan(id)
  return { ...s, exams: [...s.exams, { ...exam, id }], plans: [...s.plans, ...p.items.map((it) => ({ ...it, id: rid() }))] }
}
