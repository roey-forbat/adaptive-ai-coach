// The shape of GET /api/today (src/coach/services/today.py). Kept in sync by hand;
// the Python test checks the keys, and the app treats every field as optional where null.

export type Tone = 'good' | 'note' | 'warn'
export type Level = 'green' | 'amber' | 'red'

export type Insight = { tone: Tone; text: string }

export type Session = {
  kind: 'quality' | 'easy' | 'long' | 'test' | 'race' | 'strength' | 'rest' | 'cross'
  family: 'run' | 'strength' | 'other' | null // other: cross-training (v3-6)
  done: boolean | null
  title: string
  short: string
  detail: string | null
  km: number | null
  flexible: boolean
  hint: string | null
  if_tired: string | null // v3-7: the lighter option, decided in advance
  watch_file?: boolean // v3-7: GET /api/workout/{date}.fit has a file for it
  notes: Insight[]
}

// Horizon (src/coach/session_face.py): the session as a skyline. Widths are approximate.
export type Hill = { effort: 'easy' | 'steady' | 'hard' | 'rest'; weight: number }
export type Rep = { label: string; pace_s: number; weight: number }
export type Lift = { name: string; sets: string; layers: number | null; focus: string | null }

export type Hero = {
  title: string
  sub: string | null
  note: string | null // the plan's own words, when the title doesn't say it all
  cue: string | null
  hills: Hill[] | null // null: the text couldn't be read exactly (plain ground)
  planned_hills: Hill[] | null // set when low recovery turned a quality session easy
  lifts: Lift[] | null
  reps: Rep[] | null // after an interval session, from the recording
  eased?: boolean // the safety rules turned today's quality session into an easy run
}

export type WeekDay = {
  date: string
  family: 'run' | 'strength' | 'other' | null
  km: number | null
  status: DayStatus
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
  garmin_key?: { state: 'soon' | 'expired'; title: string; text: string; url: string } | null
  hero?: Hero // missing only in an offline copy saved by an older version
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
    intervals?: Intervals | null // v3-7: the reps, from the activity's FIT file
    run_id?: number | null // v3-8a: GET /api/run/{id} has this run in detail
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
    days?: WeekDay[]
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
  detail?: boolean // v3-8a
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
  labels: [string, string, string] // "Quality" / "Easy" / "Long", or "Quality · Tue" on chosen days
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
      can_change_days: boolean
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
        weekly_structure: { day: string; session: string; kind: string }[] // kind "header": a heading row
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
  // Only when asked for (after "Use these days"): training events no planned event uses.
  leftovers?: { count: number; series: { title: string; weekday: number; count: number }[] }
}

// GET /api/days, POST /api/days/preview (src/coach/services/plan_days.py, v3-3b)
export type DayMark = 'run' | 'gym' | 'off'
export type DayKey = 'sun' | 'mon' | 'tue' | 'wed' | 'thu'
export type TrainingDays = Record<DayKey, DayMark>

export type DaysView = {
  can_change: boolean
  days: TrainingDays
  start_weeks: { week: number; start: string }[]
}

export type DaysPreview = {
  id: string
  from: { week: number; start: string }
  strip: { day: string; kind: 'strength' | 'quality' | 'easy' | 'long' | 'rest'; title: string; reason: string }[]
  warnings: string[]
  notes: string[]
  weeks: { week: number; start: string }[]
}

// GET /api/proposals (src/coach/services/proposals.py: refresh)
export type ProposedSession = {
  kind: string
  title: string
  km: number | null
  detail: string | null
  hills?: Hill[] | null
}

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
  exercises?: ExerciseTrend[] // v3-8b
  year?: YearView // v3-8c, always 12 months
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
    race_forecast?: RaceForecast | null // v3-7: services/progress.py _race_forecast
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
  chat_url: string | null // added by the API from COACH_CHAT_URL (not by build_coach)
  days?: WeekDay[] // v4-2: this week, drawn as hills at the top (today.week_strip)
  changes?: ChangeEffect[] // v3-7: services/changes.py build_changes
}

export type ChangeMetric = {
  key: string
  label: string
  unit: string
  before: number | null
  after: number | null
  better: 'lower' | 'higher' | 'neutral'
}

export type ChangeEffect = {
  day: string
  kind: 'plan' | 'suggestion' | 'injury'
  label: string
  title: string | null
  days_after: number
  window: number
  status: 'too_early' | 'partial' | 'complete'
  metrics: ChangeMetric[]
}

export type CheckInBody = {
  rpe: number | null
  soreness: number | null
  fatigue: number | null
  pain: string | null
  ill: boolean
}

// GET /api/plan-updates (src/coach/services/plan_updates.py, plan_setup.replan_view)
export type PlanWeekChange = {
  week: number
  start: string
  phase: string
  before_km: number | null
  after_km: number | null
  before_long_km: number | null
  after_long_km: number | null
  sessions: { label: string; before: string; after: string }[]
}

export type PlanUpdate = {
  id: number
  created_utc: string
  rules: ('new_fitness' | 'off_track')[]
  reasons: string[]
  from_week: number
  advice_only: boolean
  pace_changes: { zone: string; before: string; after: string }[]
  changes: PlanWeekChange[]
  goal: { verdict: string; text: string } | null
  warnings: string[]
}

export type PlanUpdates = {
  updates: PlanUpdate[]
  undo: { version: number; created_utc: string; source: 'replan' | 'generated' } | null
}

export type PlanUpdateApplied = { version: number; calendar: { start: string; end: string } | null }

// GET /api/setup and POST /api/setup/preview (src/coach/services/plan_setup.py setup_view, plan_view)
export type DistanceId = '10k' | 'half' | 'marathon'

export type SetupInfo = {
  today: string
  running: {
    status: 'ok' | 'insufficient'
    weekly_km: number | null
    long_km: number | null
    weeks: number
    reasons: string[]
  }
  fitness: {
    status: 'estimate' | 'lower_bound' | 'insufficient'
    vdot: number | null
    best: { date: string; km: number; time: string } | null
    reasons: string[]
  }
  distances: { id: DistanceId; label: string; min_weeks: number; max_weeks: number }[]
  current: { race: string; date: string } | null
  can_keep_gym: boolean
}

export type SetupBody = {
  race_name: string
  race_date: string
  distance: DistanceId
  goal_time?: string
  weekly_km?: number
  long_km?: number
  result_distance?: '5k' | DistanceId
  result_time?: string
  keep_gym: boolean
}

export type NewPlan = {
  title: string
  race: { name: string; date: string; distance_km: number; goal_time: string | null; goal_pace: string | null }
  start: { date: string; weekly_km: number; long_km: number; vdot: number; vdot_source: 'estimate' | 'lower_bound' | 'entered' }
  goal: {
    verdict: 'no_goal' | 'within' | 'realistic' | 'ambitious' | 'very_ambitious'
    text: string
    predicted: string
    suggested_goal: string
  }
  warnings: string[]
  paces: { type: string; pace: string }[]
  weeks: {
    week: number
    start: string
    phase: string
    total_km: number | null
    long_km: number | null
    sessions: { label: string; text: string }[]
  }[]
  gym: { name: string; exercises: string[] }[]
}

// GET /api/injury (src/coach/services/injury.py `view`), v3-7. Kept in sync by hand.
export type InjuryPeriod = {
  start: string
  end: string
  note: string | null
  return_end: string
  phase: 'injured' | 'return' | 'upcoming'
  return_week: number | null
  summary: string
  can_end_today: boolean // injured, and it started before today (else: Remove)
}

export type Injury = { period: InjuryPeriod | null; return_shares?: number[]; max_days: number }

export type LoadPoint = { ctl: number | null; atl: number | null; tsb: number | null }

export type RaceForecast = {
  race: string
  date: string
  days: number
  now: LoadPoint
  race_morning: LoadPoint
  notes: string[]
}

export type Intervals = {
  summary: string
  source: 'workout' | 'laps'
  reps: { n: number; distance_m: number; time_s: number; pace_s: number; avg_hr: number | null }[]
  rest_s: number | null
}

// GET /api/run/{id} (src/coach/services/run_detail.py, analytics/run_detail.py)
export type RunHalf = { pace_s: number; avg_hr: number }

export type RunDetail = {
  id: number
  date: string
  time: string
  name: string | null
  distance_m: number
  time_s: number
  avg_hr: number | null
  climb_m: number | null
  splits: { n: number; distance_m: number; time_s: number; pace_s: number; avg_hr: number | null; climb_m: number | null }[]
  zones: { zone: number; low: number | null; high: number | null; seconds: number }[] | null
  drift: { pct: number; first: RunHalf; second: RunHalf } | null
  drift_reason: string | null
  drift_read: Insight | null
  drift_history: { date: string; km: number; pct: number }[]
  series: { km: number; pace_s: number | null; hr: number | null; alt_m: number | null }[]
}

// v3-8c: the last 12 months, day by day (src/coach/analytics/year.py); only trained days listed
export type YearView = {
  start: string // a Monday
  end: string
  data_from: string | null
  training_days: number
  hours: number
  days: { date: string; minutes: number; run_min: number; strength_min: number; other_min: number; run_km: number | null }[]
  months: { month: string; days: number; minutes: number }[]
}

// v3-8b: one gym exercise over time (src/coach/analytics/strength_progress.py)
export type ExerciseTrend = {
  name: string
  weighted: boolean
  points: {
    date: string
    sets: number
    reps: number | null
    weight_kg: number | null
    volume_kg: number | null
    one_rm_kg: number | null
  }[]
  same_weight_sessions: number | null
}
