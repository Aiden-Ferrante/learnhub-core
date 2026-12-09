"use client"

/** /courses/[id]/chapters/[chapterKey]/learn — the chapter's Review, entered from the hub's
 *  Review card. Since 2026-12-08 its questions are Claude's: the chapter pack's practice
 *  MCQs (see surfaces/practicing/chapter-review). The concept-matching blocks it replaced
 *  were far too easy (human, 2026-12-08). */

import { use } from "react"
import Link from "next/link"
import { StudyPage } from "@/kit/study"
import { chaptersHref, CourseFallback, plainTitle, useChapterPack, useChapters, useCourseData } from "@/surfaces/library"
import { ChapterReview } from "@/surfaces/practicing"

export default function ChapterReviewPage({ params }: { params: Promise<{ courseId: string; chapterKey: string }> }) {
  const { courseId, chapterKey: raw } = use(params)
  const chapterKey = decodeURIComponent(raw)

  const data = useCourseData(courseId)
  const { chapters, numbers } = useChapters(data.tree)
  const chapter = chapters.find((c) => c.sectionKey === chapterKey)
  const docId = data.course?.learnDocId ?? undefined
  const { pack, loading, ensure } = useChapterPack(docId, chapter)

  if (!data.course) {
    return (
      <StudyPage>
        <CourseFallback isInitialized={data.isInitialized} />
      </StudyPage>
    )
  }
  const chapterNo = chapter ? numbers.get(chapter.id) : undefined
  const back = chaptersHref(courseId, chapterKey)
  const title = chapter ? plainTitle(chapter) : "This chapter"

  return (
    <StudyPage>
      <div className="flex flex-col gap-4">
        <Link href={back} className="text-meta text-muted-foreground hover:text-foreground">
          ← {chapterNo ? `Chapter ${chapterNo}` : "Chapter"}
        </Link>
        <div>
          <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            {`Review · Chapter ${chapterNo ?? ""}`.trim()}
          </span>
          <h1 className="font-serif text-2xl font-semibold">{title}</h1>
        </div>
        {!chapter ? (
          <p className="text-muted-foreground">{data.loading ? "Loading…" : "This chapter is not in the outline."}</p>
        ) : loading ? (
          <p className="text-muted-foreground">Loading…</p>
        ) : (
          <ChapterReview
            pack={pack}
            packHref={(key) => `/courses/${courseId}/packs/${key}?tab=today`}
            onBuild={() => ensure.fire()}
            building={ensure.pending}
            buildError={ensure.error?.message ?? null}
          />
        )}
      </div>
    </StudyPage>
  )
}
