import { ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { CATEGORY_LABEL, CONFIDENCE_LABEL, location } from '@/lib/format'
import type { Issue } from '@/lib/types'
import { cn } from '@/lib/utils'
import { CodeBlock } from './misc'
import { SeverityMark } from './severity'

export function IssueCard({ issue, initiallyOpen = false }: { issue: Issue; initiallyOpen?: boolean }) {
  const [open, setOpen] = useState(initiallyOpen)
  return (
    <li className="border-b last:border-0">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex w-full items-start gap-3 px-4 py-3.5 text-left hover:bg-raised/50 sm:px-5"
      >
        <ChevronRight
          className={cn('mt-0.5 size-4 shrink-0 text-faint transition-transform', open && 'rotate-90')}
        />
        <SeverityMark severity={issue.severity} compact />
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium break-words">
            {issue.title}
            {issue.is_new && (
              <span className="ml-2 rounded bg-violet/20 px-1.5 py-0.5 text-xs font-medium text-violet-ink">
                novo
              </span>
            )}
          </span>
          <span className="mt-0.5 block font-mono text-[12.5px] break-all text-faint">{location(issue)}</span>
        </span>
        <span className="hidden shrink-0 text-[13px] text-soft md:block">
          {CATEGORY_LABEL[issue.category]}
        </span>
      </button>
      {open && (
        <div className="animate-appear space-y-4 px-4 pb-5 sm:pr-5 sm:pl-12">
          <p className="max-w-prose text-sm leading-relaxed text-soft">{issue.message}</p>
          {issue.evidence && (
            <CodeBlock
              code={issue.evidence}
              start={issue.rule_id === 'architecture/import-cycle' ? null : issue.start_line}
            />
          )}
          {issue.recommendation && (
            <p className="max-w-prose text-sm leading-relaxed">
              <strong className="font-medium">O que fazer:</strong> {issue.recommendation}
            </p>
          )}
          <p className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-faint">
            <span>Detectado por {issue.tool}</span>
            <span className="font-mono">{issue.rule_id}</span>
            <span>confiança {CONFIDENCE_LABEL[issue.confidence]}</span>
            {issue.cwe && <span>{issue.cwe}</span>}
            {issue.in_test && <span>em arquivo de teste</span>}
            {issue.also_detected_by.length > 0 && (
              <span>também apontado por {issue.also_detected_by.join(', ')}</span>
            )}
          </p>
        </div>
      )}
    </li>
  )
}
