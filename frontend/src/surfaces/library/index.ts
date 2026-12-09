/** Library — the shelf and the course home: pick a course, see where you stand.
 *
 *  This file is the surface's HUB: the only legal import surface from outside.
 *  Owns the course model (courses/course-tags/cover), the shelf + course home
 *  screens, the syllabus tree, the next-step rule, and the course data hooks.
 *  Depends on: processing (document list), concepts (mastery dot), gateways/, kit/. */

export { ChapterCards, chaptersHref, plainTitle, useChapters } from "@/surfaces/library/chapter-cards"
export { ChapterDashboard, chapterPathHref, chapterStepHref, chapterSteps, stepLabel } from "@/surfaces/library/chapter-path"
export { CourseDesk } from "@/surfaces/library/course-desk"
export { CourseFallback } from "@/surfaces/library/course-guard"
export { CourseShelf } from "@/surfaces/library/course-shelf"
export { TodayStrip, UpNextPlan, useUpNext } from "@/surfaces/library/up-next"
export { StudyHeatmap } from "@/surfaces/library/study-heatmap"
export { SyllabusTree } from "@/surfaces/library/syllabus-tree"
export { useCourseChapters, useChapterList } from "@/surfaces/library/use-course-chapters"
export { useCourseData, type CourseData } from "@/surfaces/library/use-course-data"
export { useNextStep, type NextStep } from "@/surfaces/library/use-next-step"
export { type Course } from "@/surfaces/library/courses"
export { CourseCover } from "@/surfaces/library/course-card"
export { allTags, matches, sameTag } from "@/surfaces/library/course-tags"
export { courseFromDocument } from "@/surfaces/library/courses"
export { COURSE_COLORS, coverColor } from "@/surfaces/library/cover"
export { useCourseTags } from "@/surfaces/library/use-course-tags"
export { useReadingPositions, useShelfMastery } from "@/surfaces/library/use-library-queries"
export { useChapterPack } from "@/surfaces/library/use-chapter-pack"
