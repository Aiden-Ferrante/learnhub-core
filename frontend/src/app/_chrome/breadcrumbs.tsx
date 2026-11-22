"use client"

import { Suspense } from "react"
import Link from "next/link"
import { usePathname, useSearchParams } from "next/navigation"
import { ChevronRight } from "lucide-react"
import { useDocuments } from "@/surfaces/processing"
import { cleanCourseTitle } from "@/kit/lib/course-title"
import { scopeFromSegments } from "@/kit/lib/scope-url"
import { fetchDocumentConcepts } from "@/gateways/api/concepts"
import { fetchOutline } from "@/gateways/api/outline"
import { fetchPack } from "@/gateways/api/packs"
import { chaptersFromOutline, resolveChapterForScope } from "@/gateways/api/toc"
import { qk } from "@/kit/data/query-keys"
import { useApi } from "@/kit/data/use-api"
import { usePrograms } from "@/surfaces/programs"

/** Fixed labels for course sub-routes (docs/ui-spec.md §2). `chapter` and `packs/[key]`
 *  get their titles from the outline and the pack. */
const SUBPAGE_LABELS: Record<string, string> = {
  review: "Review",
  read: "Read",
  chapter: "Reading",
  concepts: "Concepts",
  skeleton: "Skeleton",
  packs: "Exam packs",
  edit: "Edit",
}

type Crumb = { label: string; href?: string }

/** "Library › <course> › <surface> [› <pack> | <concept>]" on course routes; empty
 *  elsewhere. The single back affordance on every course route, so it shows at every
 *  width. Titles come from the shared query cache (outline, pack, concepts), the same
 *  entries the surfaces read. Suspense: it reads `?concept=` through useSearchParams. */
export function Breadcrumbs() {
  return (
    <Suspense fallback={null}>
      <CourseCrumbs />
    </Suspense>
  )
}

function CourseCrumbs() {
  const pathname = usePathname()
  const search = useSearchParams()
  const { documents } = useDocuments()

  const segments = pathname.split("/").filter(Boolean)
  const onCourse = segments[0] === "courses" && segments.length >= 2
  const courseId = onCourse ? decodeURIComponent(segments[1]) : ""
  const doc = onCourse ? documents.find((d) => d.id === courseId) : undefined
  const learnDocId = doc?.learnDocId
  const sub = segments[2]

  const chapterScope = sub === "chapter" ? scopeFromSegments(segments.slice(3)) : null
  // /courses/[id]/chapters/[chapterKey][/step/[n]] — the chapter hubs (v0.31.4+).
  const hubKey = sub === "chapters" && segments[3] ? decodeURIComponent(segments[3]) : null
  const outline = useApi(
    qk.outline(learnDocId),
    (signal) => fetchOutline(learnDocId, signal),
    { enabled: Boolean(learnDocId && (chapterScope || hubKey)), staleMs: 5 * 60 * 1000 },
  )
  const packKey = sub === "packs" && segments[3] ? decodeURIComponent(segments[3]) : null
  const pack = useApi(qk.pack(packKey ?? ""), (signal) => fetchPack(packKey ?? "", signal), {
    enabled: Boolean(packKey),
  })

  const conceptKey = sub === "concepts" ? search.get("concept") : null
  const concepts = useApi(qk.concepts(learnDocId), (signal) => fetchDocumentConcepts(learnDocId, signal), {
    enabled: Boolean(learnDocId && conceptKey),
  })

  if (segments[0] === "programs" && segments[1]) return <ProgramCrumbs segments={segments} />
  if (segments[0] === "calendar" && segments[1] === "exam") return <CrumbTrail crumbs={[{ label: "Calendar", href: "/calendar" }, { label: "Plan to an exam" }]} />
  if (segments[0] === "search") return <SearchCrumbs segments={segments} q={search.get("q")} name={search.get("name")} />
  if (!onCourse) return null

  const crumbs: Crumb[] = [{ label: "Library", href: "/courses" }]
  const title = doc ? cleanCourseTitle(doc.name).title : null
  if (title) crumbs.push({ label: title, href: `/courses/${segments[1]}` })

  const hubHref = (key: string) => `/courses/${segments[1]}/chapters/${encodeURIComponent(key)}`
  // "6 · Unsupervised Learning: Clustering": the number comes from a numeric key (toc:6).
  const chapterLabel = (c: { key: string; title: string } | undefined) => {
    if (!c) return null
    const n = /^toc:(\d+)$/.exec(c.key)?.[1]
    const t = c.title.replace(/^\s*\d+\s*[.:]?\s*/, "")
    return n ? `${n} · ${t}` : t
  }

  if (sub === "chapter") {
    const entries = outline.data?.outline ?? []
    const chapters = chaptersFromOutline(entries)
    const { chapterKey } = chapterScope ? resolveChapterForScope(chapters, [], chapterScope) : { chapterKey: null }
    const chapter = chapters.find((c) => c.key === chapterKey)
    // The reader's chapter crumb leads back to that chapter's hub.
    crumbs.push({ label: chapterLabel(chapter) || SUBPAGE_LABELS.chapter, href: chapterKey ? hubHref(chapterKey) : undefined })
    crumbs.push({ label: "Reading" })
  } else if (sub === "chapters" && hubKey) {
    const chapter = chaptersFromOutline(outline.data?.outline ?? []).find((c) => c.key === hubKey)
    crumbs.push({ label: chapterLabel(chapter) || "Chapter", href: hubHref(hubKey) })
    if (segments[4] === "step") crumbs.push({ label: stepCrumb(outline.data?.outline ?? [], hubKey, Number(segments[5]) || 1) })
    if (segments[4] === "learn") crumbs.push({ label: "Review" })
  } else if (sub === "packs" && packKey) {
    crumbs.push({ label: SUBPAGE_LABELS.packs, href: `/courses/${segments[1]}/packs` })
    crumbs.push({ label: pack.data?.title || "Pack" })
  } else if (sub === "concepts" && conceptKey) {
    crumbs.push({ label: SUBPAGE_LABELS.concepts, href: `/courses/${segments[1]}/concepts` })
    const concept = concepts.data?.concepts?.find((c) => c.conceptKey === conceptKey)
    crumbs.push({ label: concept?.name || "Concept" })
  } else if (sub && SUBPAGE_LABELS[sub]) {
    crumbs.push({ label: SUBPAGE_LABELS[sub] })
  }

  return <CrumbTrail crumbs={crumbs} />
}

/** "Library › <program> [› <track>]" on program routes. */
function ProgramCrumbs({ segments }: { segments: string[] }) {
  const programs = usePrograms()
  const pid = decodeURIComponent(segments[1])
  const program = programs.state.programs.find((p) => p.id === pid)
  const crumbs: Crumb[] = [{ label: "Library", href: "/courses" }, { label: program?.name ?? "Program", href: `/programs/${segments[1]}` }]
  if (segments[2] === "tracks" && segments[3]) {
    const track = program?.tracks.find((t) => t.id === decodeURIComponent(segments[3]))
    crumbs.push({ label: track?.name ?? "Track" })
  }
  return <CrumbTrail crumbs={crumbs} />
}

/** "Library › Search [› idea | Review]" on search routes. */
function SearchCrumbs({ segments, q, name }: { segments: string[]; q: string | null; name: string | null }) {
  const crumbs: Crumb[] = [{ label: "Library", href: "/courses" }]
  if (!segments[1]) crumbs.push({ label: q ? `Search · ${q}` : "Search" })
  else {
    crumbs.push({ label: "Search", href: q ? `/search?q=${encodeURIComponent(q)}` : undefined })
    crumbs.push({ label: segments[1] === "concept" ? (name ?? "Idea") : "Review" })
  }
  return <CrumbTrail crumbs={crumbs} />
}

function CrumbTrail({ crumbs }: { crumbs: Crumb[] }) {
  return (
    <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-sm text-muted-foreground">
      {crumbs.map((c, i) => {
        const last = i === crumbs.length - 1
        return (
          <span key={`${i}-${c.label}`} className="flex min-w-0 items-center gap-1.5">
            <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground/50" aria-hidden />
            {c.href && !last ? (
              <Link
                href={c.href}
                title={c.label}
                className="max-w-[16ch] truncate transition-colors hover:text-foreground sm:max-w-[28ch]"
              >
                {c.label}
              </Link>
            ) : (
              <span
                title={c.label}
                aria-current={last ? "page" : undefined}
                className="max-w-[16ch] truncate text-foreground/80 sm:max-w-[28ch]"
              >
                {c.label}
              </span>
            )}
          </span>
        )
      })}
    </nav>
  )
}

const EXTRA = /^(exercises?|solutions?|answers?|problems?|notes|references|bibliography|further reading|projects?)\b/i

/** The step crumb names the section by the book's number (6.3), like the path does; it walks
 *  the chapter's depth-1 outline entries the way chapterSteps walks the tree. Falls back to
 *  "Step N" for an unnumbered section. */
function stepCrumb(
  entries: { sectionKey: string; title: string; listDepth: number; numberKey: string | null; hiddenReason?: string | null }[],
  chapterKey: string,
  n: number,
): string {
  const start = entries.findIndex((e) => e.listDepth === 0 && e.sectionKey === chapterKey)
  const kids: typeof entries = []
  for (let i = start + 1; start >= 0 && i < entries.length && entries[i].listDepth > 0; i++) {
    const e = entries[i]
    const title = e.title.replace(/^\s*\d+(\.\d+)*\s*[.:)]?\s*/, "").replace(/^[\s–—-]+/, "")
    if (e.listDepth === 1 && !e.hiddenReason && !EXTRA.test(title)) kids.push(e)
  }
  const e = kids[n - 1]
  const num = e?.numberKey ?? (e ? /^toc:(\d+(?:\.\d+)+)$/.exec(e.sectionKey)?.[1] : undefined)
  return num ?? `Step ${n}`
}
