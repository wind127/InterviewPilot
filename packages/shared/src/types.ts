export type EvidenceLink = {
  source_type: string
  source_id: string
  anchor: string
  excerpt: string
  speaker?: 'interviewer' | 'candidate'
  start_sec?: number
  end_sec?: number
  time_range?: string
}

export type ResumeProfile = {
  profile_id: string
  display_name: string
  resume_summary: string
  tracked_topics: string[]
  last_report_ids: string[]
}

export type RecordingContext = {
  recording_id: string
  transcript_segments: Array<{
    speaker: string
    start_sec: number
    end_sec: number
    text: string
  }>
}

export type GapItem = {
  question_index?: number
  title: string
  detail: string
  topic_tag: string
  evidence: EvidenceLink[]
}

export type ResumeSuggestion = {
  resume_section_id: string
  issue_source: string
  linked_experience: string
  suggested_rewrite: string
  evidence: EvidenceLink[]
}

export type MockQuestion = {
  question_id: string
  prompt: string
  intent: string
  topic_tag: string
  evidence: EvidenceLink[]
}
