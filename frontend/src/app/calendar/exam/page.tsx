"use client"

import { StudyPage } from "@/kit/study"
import { ExamPlanner } from "@/surfaces/calendar"

export default function ExamPlanRoute() {
  return (
    <StudyPage wide>
      <ExamPlanner />
    </StudyPage>
  )
}
