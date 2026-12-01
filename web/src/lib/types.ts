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
  recent: RecentWorkout[]
}

export type RecentWorkout = {
  id: number
  date: string
  time: string | null
  family: string
  name: string | null
  km: number | null
  minutes: number | null
  pace: string | null
  avg_hr: number | null
}

// POST /api/sync (services.sync.refresh)
export type SyncResult = {
  busy: boolean
  forced?: boolean
  changed: boolean
  sources: { source: 'gcal' | 'garmin'; status: 'off' | 'fresh' | 'ok' | 'failed'; changed: boolean; message?: string | null }[]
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

// GET /api/proposals (src/coach/services/proposals.py: refresh)
export type ProposedSession = { kind: string; title: string; km: number | null; detail: string | null }

export type Proposal = {
  id: number
  rule: 'ease_quality' | 'cap_long_run' | 'pain_long_run' | 'ease_after_effort'
  date: string
  title: string
  reason: string
  current: ProposedSession
  proposed: ProposedSession
}

export type WriteResult = { created: number; updated: number; stale: number; failed: number; errors: string[] }

// GET /api/progress (src/coach/services/progress.py)
type Compare = { last_7d: number | null; prior_avg: number | null }

export type Progress = {
  weeks: number
  ranges: number[]
  start: string
  end: string
  demo: boolean
  overview: {
    run_km: Compare
    runs: Compare
    strength_sessions: Compare
    training_hours: Compare
    adherence_pct_7d: number | null
    sleep_h_7d: number | null
    hrv_7d: number | null
    hrv_status: string
    rhr_7d: number | null
  }
  weekly_km: { week: string; km: number | null; runs: number; pace_s: number | null }[]
  pace: { date: string; pace_s: number | null; median_s: number | null; km: number | null }[]
  training: { week: string; run_h: number; strength_h: number; other_h: number }[]
  strength: { week: string; sessions: number; sets: number }[]
  recovery: {
    date: string
    hrv: number | null
    hrv_7d: number | null
    hrv_low: number | null
    hrv_high: number | null
    rhr_7d: number | null
    rhr_base: number | null
    sleep_h: number | null
    sleep_7d: number | null
  }[]
  load: {
    summary: {
      status: 'ok' | 'incomplete' | 'insufficient_baseline'
      reasons: string[]
      atl: number | null
      ctl: number | null
      tsb: number | null
      acwr: number | null
      ctl_change_7d: number | null
      history_days: number
    }
    series: { date: string; load: number | null; atl: number | null; ctl: number | null; tsb: number | null }[]
  } | null
  fitness: {
    status: 'estimate' | 'lower_bound' | 'insufficient'
    vdot: number | null
    reasons: string[]
    runs_used: number
    basis: { date: string; km: number; time: string; pace: string; test_like: boolean } | null
    race: {
      name: string
      distance_km: number
      goal: string | null
      goal_s: number | null
      goal_vdot: number | null
      predicted: string | null
      predicted_s: number | null
    }
    equivalents: { name: string; time: string }[]
    zones: { name: string; fast: string; slow: string }[]
    trend: { date: string; vdot: number | null; predicted_s: number | null }[]
  }
  goal: {
    name: string
    date: string
    days_to_go: number | null
    longest_km: number | null
    peak_km: number | null
    peak_by: string | null
    status: string
    insights: Insight[]
  } | null
}

// GET /api/coach (src/coach/services/coach_view.py)
export type Review = {
  week: number
  of: number
  phase: string
  start: string
  end: string
  headline: string
  tone: Tone
  stats: { label: string; value: string; sub: string | null }[]
  went_well: Insight[]
  watch: Insight[]
  next: { week: number; phase: string; target_km: number | null; sessions: { date: string; text: string }[] } | null
  suggestions: Insight[]
}

export type CoachData = {
  today: string
  available: boolean
  this_week: Review | null
  last_week: Review | null
  posted: string | null
  summary: string
}

export type CheckInBody = {
  rpe: number | null
  soreness: number | null
  fatigue: number | null
  pain: string | null
  ill: boolean
}
