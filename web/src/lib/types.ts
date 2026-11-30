// The shape of GET /api/today (src/coach/services/today.py). Kept in sync by hand;
// the Python test checks the keys, and the app treats every field as optional where null.

export type Tone = 'good' | 'note' | 'warn'
export type Level = 'green' | 'amber' | 'red'

export type Insight = { tone: Tone; text: string }

export type Session = {
  kind: 'quality' | 'easy' | 'long' | 'test' | 'race' | 'strength' | 'rest'
  family: 'run' | 'strength' | null
  done: boolean | null
  title: string
  short: string
  detail: string | null
  km: number | null
  flexible: boolean
  hint: string | null
  notes: Insight[]
}

export type CheckInValues = {
  rpe: number | null
  soreness: number | null
  fatigue: number | null
  pain_location: string | null
  ill: boolean
}

export type Today = {
  date: string
  demo: boolean
  phase: 'before' | 'after'
  session: Session | null
  readiness: { level: Level; label: string; intensity_allowed: boolean; reasons: Insight[] }
  brief: {
    headline: string
    plan: string[]
    readiness: string[]
    adjustments: Insight[]
    focus: Insight | null
  } | null
  take: {
    day: string
    when: 'today' | 'yesterday' | 'earlier'
    family: string
    title: string
    tag: string
    tone: Tone
    headline: string
    planned: string | null
    stats: { label: string; value: string; sub: string | null }[]
    points: Insight[]
    next: Insight | null
  } | null
  checkin: { done: boolean; trained: boolean; values: CheckInValues | null; pain_areas: string[] }
  tomorrow: Session | null
  recovery: {
    title: string
    status: string
    hrv_7d_ms: number | null
    hrv_range_ms: [number, number] | null
    resting_hr_7d: number | null
    resting_hr_baseline: number | null
    sleep_7d_h: number | null
  }
  goal: { name: string; date: string; days_to_go: number; goal_time: string | null } | null
  week: {
    number: number
    of: number
    phase: string
    done_km: number | null
    target_km: number | null
    plan_pct: number | null
  } | null
  sync: { garmin: string | null; calendar: string | null }
}

// GET /api/plan (src/coach/services/plan.py)
export type DayStatus = 'done' | 'today' | 'upcoming' | 'missed' | 'rest'

export type PlanDay = {
  date: string
  status: DayStatus
  kind: Session['kind'] | 'none'
  kind_label: string
  title: string
  km: number | null
  detail: string | null
  actual: string | null
  flexible: boolean
}

export type ProgramWeekRow = {
  week: number
  start: string
  end: string
  phase: string
  quality: string
  easy: string
  long: string
  total_km: number | null
  state: 'past' | 'current' | 'future'
}

export type Plan =
  | { available: false }
  | {
      available: true
      today: string
      race: {
        name: string
        date: string
        distance_km: number
        goal_time: string | null
        goal_pace: string | null
        start_date: string
      }
      week: {
        number: number
        of: number
        phase: string
        start: string
        end: string
        block: { number: number; name: string } | null
        target_km: number | null
        done_km: number
        from_calendar: boolean
        days: PlanDay[]
        suggestions: Insight[]
      } | null
      program: {
        title: string
        notes: string[]
        weekly_structure: { day: string; session: string }[]
        paces: { type: string; pace: string; rpe: string; purpose: string }[]
        blocks: { number: number; name: string; goal: string; weeks: ProgramWeekRow[] }[]
        race_week: { date: string; plan: string }[]
        race_strategy: { segment: string; pace: string; guidance: string }[]
        race_note: string | null
        success_signs: string[]
      }
      calendar: {
        read: boolean
        write: boolean
        default_from: string
        default_to: string
        min: string
        max: string
      }
    }

export type CalendarChange = {
  date: string
  action: 'create' | 'update' | 'unchanged'
  title: string
  time: string
  current: string | null
  description: string
}

export type CalendarPreview = {
  id: string
  start: string
  end: string
  counts: { create: number; update: number; unchanged: number }
  pending: number
  can_write: boolean
  changes: CalendarChange[]
}

export type WriteResult = { created: number; updated: number; stale: number; failed: number; errors: string[] }

export type CheckInBody = {
  rpe: number | null
  soreness: number | null
  fatigue: number | null
  pain: string | null
  ill: boolean
}
