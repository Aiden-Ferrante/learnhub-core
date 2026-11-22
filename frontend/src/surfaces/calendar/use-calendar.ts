"use client"

/** The Calendar's reads and its one write.
 *
 *  - `useCalendarPlan`: user settings `calendar` (budget, new-concept cap, planned items,
 *    exams). Edits write through the query cache, then save the WHOLE object in one serial
 *    lane (the settings PUT merges top-level keys); refused until loaded.
 *  - `useCalendarData`: the review calendar (per local day), study sessions, and the course
 *    list keyed both ways (course id ↔ learnDocId). */

import { useQueryClient } from "@tanstack/react-query"
import { useMemo } from "react"
import { fetchReviewCalendar, fetchSessions, type CalendarDay, type WorkingSession } from "@/gateways/api/planner"
import { fetchUserSettings, saveUserSettings } from "@/gateways/api/user-settings"
import { qk, unwrap, useApi, useApiMutation } from "@/kit/data"
import { courseFromDocument, type Course } from "@/surfaces/library"
import { useDocuments } from "@/surfaces/processing"
import { DEFAULT_CALENDAR, iso, normalizeCalendar, type CalendarState } from "@/surfaces/calendar/calendar-model"

export const CALENDAR_KEY = ["user-settings", "calendar"] as const
const HORIZON = 120
const SESSION_DAYS = 120

export function useCalendarPlan() {
  const client = useQueryClient()
  const query = useApi([...CALENDAR_KEY], (signal) => fetchUserSettings(signal).then((s) => normalizeCalendar(s.calendar)))
  const save = useApiMutation((next: CalendarState) => saveUserSettings({ calendar: next }), { serialKey: "calendar" })
  const update = (change: (prev: CalendarState) => CalendarState) => {
    const prev = client.getQueryData<CalendarState>([...CALENDAR_KEY])
    if (!prev) return
    const next = change(prev)
    client.setQueryData([...CALENDAR_KEY], next)
    save.fire(next)
  }
  return {
    state: query.data ?? DEFAULT_CALENDAR,
    ready: query.data !== undefined,
    update,
    saveError: save.error,
    retry: () => query.data && save.fire(query.data),
  }
}
export type CalendarPlanApi = ReturnType<typeof useCalendarPlan>

export type DaySessions = { minutes: number; sessions: WorkingSession[] }

export function useCalendarData() {
  const calendar = useApi(qk.reviewCalendar(HORIZON), (signal) => unwrap(fetchReviewCalendar(HORIZON, signal)))
  const sessions = useApi(qk.sessions(SESSION_DAYS), (signal) => unwrap(fetchSessions(SESSION_DAYS, undefined, signal)))
  const { documents } = useDocuments()
  const courses = useMemo(() => documents.map(courseFromDocument), [documents])
  const byId = useMemo(() => new Map(courses.map((c) => [c.id, c])), [courses])
  const byDoc = useMemo(() => new Map(courses.filter((c) => c.learnDocId).map((c) => [c.learnDocId as string, c])), [courses])

  const dueByDay = useMemo(() => new Map((calendar.data?.days ?? []).map((d) => [d.date, d])), [calendar.data])
  const doneByDay = useMemo(() => {
    const m = new Map<string, DaySessions>()
    for (const s of sessions.data?.sessions ?? []) {
      const day = iso(new Date(s.start * 1000))
      const cur = m.get(day) ?? { minutes: 0, sessions: [] }
      cur.minutes += s.durationMin
      cur.sessions.push(s)
      m.set(day, cur)
    }
    return m
  }, [sessions.data])

  return {
    calendar,
    sessions,
    courses,
    byId,
    byDoc,
    dueNow: calendar.data?.dueNow,
    /** Reviews due on a local day (today's count includes the overdue pile). */
    dueOn: (day: string): CalendarDay | undefined => dueByDay.get(day),
    doneOn: (day: string): DaySessions | undefined => doneByDay.get(day),
    courseOfDoc: (doc: string): Course | undefined => byDoc.get(doc),
  }
}
export type CalendarData = ReturnType<typeof useCalendarData>
