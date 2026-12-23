import { useEffect, useId, type ReactNode } from 'react'
import { filled, mesas, repRidge, REP_EDGE, ridge, RIDGE_H, titleSize, W } from '../lib/horizon'
import type { Hero, Hill } from '../lib/types'

/**
 * The top of a screen (DESIGN.md, "Horizon"): the sky says when and how things are, the hills say
 * what the session (or the plan, the year, the week, the run) is. The drawing repeats what the words next to it say, so it has a short
 * label and carries nothing alone.
 */
export type SkyName = 'dawn' | 'day' | 'rose' | 'rest' | 'cloud' | 'blue'

type Ring = [rx: number, ry: number, color: string]
const SKY: Record<SkyName, { rings: Ring[]; far: string | null }> = {
  dawn: {
    far: '#2a1b45',
    rings: [
      [560, 430, '#121838'], [430, 335, '#211f4c'], [330, 250, '#43295c'], [245, 180, '#75335f'],
      [175, 122, '#ae4552'], [112, 78, '#e0663f'], [58, 44, '#fba24a'],
    ],
  },
  day: {
    far: '#4a2a5a',
    rings: [
      [620, 470, '#1c2a5c'], [480, 370, '#3a3a78'], [370, 285, '#663f79'], [285, 215, '#9c4a69'],
      [210, 155, '#de7450'], [145, 105, '#f59a49'], [80, 62, '#ffc877'],
    ],
  },
  blue: {
    far: '#1a2a55',
    rings: [
      [560, 430, '#101a3a'], [430, 335, '#172858'], [330, 250, '#223e74'], [245, 180, '#35558c'],
      [175, 122, '#5a7aac'], [112, 78, '#90a9cc'], [58, 44, '#dbe4f1'],
    ],
  },
  rose: {
    far: '#2c1a42',
    rings: [
      [560, 430, '#121838'], [430, 335, '#201e48'], [330, 250, '#3a2558'], [245, 180, '#612f61'],
      [175, 122, '#8c3f6a'], [112, 78, '#b95c7c'], [58, 44, '#e79aa0'],
    ],
  },
  rest: {
    far: null,
    rings: [
      [560, 330, '#121838'], [450, 250, '#1d1f4b'], [360, 180, '#38285a'], [280, 120, '#613160'],
      [200, 74, '#96455c'], [120, 38, '#d2694b'],
    ],
  },
  cloud: {
    far: '#1a2340',
    rings: [
      [560, 430, '#0f162d'], [430, 335, '#141d38'], [330, 250, '#1a2543'], [245, 180, '#212e4e'],
      [175, 122, '#293859'], [112, 78, '#324465'],
    ],
  },
}

export const NIGHT = '#0b1020'

/** The phone's status bar continues the sky while this screen is open. */
function useStatusBar(color: string) {
  useEffect(() => {
    const meta = document.querySelector('meta[name="theme-color"]')
    meta?.setAttribute('content', color)
    return () => meta?.setAttribute('content', NIGHT)
  }, [color])
}

function describe(hero: Hero): string {
  if (hero.reps) return `${hero.reps.length} hills, one per rep; the taller the hill, the faster the rep.`
  if (hero.lifts) return `${hero.lifts.length} rocks, one per exercise, with a layer for each set.`
  if (hero.planned_hills) return 'Low, easy ground. The planned session is only a dotted line.'
  const hard = (hero.hills ?? []).filter((h: Hill) => h.effort === 'hard').length
  if (hard > 1) return `${hard} hills, one per rep.`
  return hero.hills ? 'The session as a skyline: low for easy running, higher for faster running.' : 'A plain horizon.'
}

function Land({ hero, flat }: { hero: Hero; flat: boolean }) {
  if (flat) return null
  if (hero.lifts) {
    return (
      <>
        {mesas(hero.lifts.map((l) => l.layers)).map((m, i) => (
          <g key={i}>
            <path d={m.path} fill={NIGHT} />
            {m.lines.map((l) => (
              <path key={l.y} d={`M${l.x1} ${l.y}H${l.x2}`} stroke="#7d4a78" strokeWidth="1.5" />
            ))}
          </g>
        ))}
      </>
    )
  }
  return (
    <>
      {hero.planned_hills ? (
        <path
          d={ridge(hero.planned_hills)}
          fill="none"
          stroke="#a9b6ce"
          strokeWidth="2"
          strokeDasharray="3 6"
          vectorEffect="non-scaling-stroke"
        />
      ) : null}
      <path d={filled(hero.reps ? repRidge(hero.reps) : ridge(hero.hills))} fill={NIGHT} />
    </>
  )
}

/**
 * A sky with a skyline in front of it, edge to edge: the top of every screen. `art` is the
 * skyline (fill it with NIGHT so it runs into the page); `sunX` moves the sun (0 to 1).
 */
export function Scene({
  sky,
  sunX,
  title,
  sub,
  top,
  art,
  describe: words,
  compact = false,
}: {
  sky: SkyName
  sunX?: number
  title: string
  sub?: ReactNode
  top: ReactNode
  art: ReactNode
  describe: string
  compact?: boolean
}) {
  const { rings, far } = SKY[sky]
  const label = useId()
  const cx = sunX == null ? 215 : W * sunX
  useStatusBar(rings[0]![2])
  return (
    <section
      aria-labelledby={label}
      className="relative -mx-4 -mt-[max(1rem,env(safe-area-inset-top))] overflow-hidden"
      style={{ background: rings[0]![2] }}
    >
      <svg aria-hidden viewBox={`0 0 ${W} 400`} preserveAspectRatio="xMidYMax slice" className="absolute inset-0 size-full">
        {rings.map(([rx, ry, c]) => (
          <ellipse key={c} cx={cx} cy="400" rx={rx} ry={ry} fill={c} />
        ))}
      </svg>
      <svg
        role="img"
        aria-label={words}
        viewBox={`0 0 ${W} ${RIDGE_H}`}
        preserveAspectRatio="none"
        className="absolute -inset-x-1 -bottom-1 w-[calc(100%+0.5rem)]"
        style={{ height: RIDGE_H }}
      >
        {far ? <path d="M0 100C40 78 70 100 110 92S190 110 240 96S330 66 390 90V130H0Z" fill={far} /> : null}
        {art}
      </svg>
      <div
        className={`relative flex flex-col px-4 pt-[max(1rem,env(safe-area-inset-top))] ${compact ? 'min-h-[21rem] pb-[9.5rem]' : 'min-h-[25rem] pb-[8.75rem]'}`}
      >
        {top}
        <h1
          id={label}
          className="mt-3 font-display leading-[0.95] tracking-[-0.01em] text-balance num"
          style={{ fontSize: compact ? `min(4.5rem, ${titleSize(title)})` : titleSize(title) }}
        >
          {title}
        </h1>
        {sub ? (
          <p className={`mt-2 leading-[1.3] font-medium ${compact ? 'text-[1.125rem]' : 'text-[1.375rem]'}`}>{sub}</p>
        ) : null}
      </div>
    </section>
  )
}

/** The name of the screen, one line about it, and at most one quiet action. */
export function ScreenHead({ name, line, children }: { name: string; line?: ReactNode; children?: ReactNode }) {
  return (
    <header className="flex items-start justify-between gap-3">
      <p className="leading-snug">
        <span className="block font-semibold">{name}</span>
        {line ? <span className="block text-haze">{line}</span> : null}
      </p>
      {children}
    </header>
  )
}

/** While a screen loads: its sky, still empty. */
export function SceneSkeleton({ label }: { label: string }) {
  return (
    <div className="space-y-6" aria-busy="true" aria-label={label}>
      <div className="-mx-4 -mt-[max(1rem,env(safe-area-inset-top))] h-[21rem] bg-[#121838]" />
      <div className="h-6 w-40 rounded-lg bg-surface" />
      <div className="h-40 rounded-[14px] bg-surface" />
    </div>
  )
}

/** Today: the session as a skyline. */
export default function Horizon({ hero, sky, top }: { hero: Hero; sky: SkyName; top: ReactNode }) {
  return (
    <Scene
      sky={sky}
      title={hero.title}
      sub={hero.sub}
      top={top}
      describe={describe(hero)}
      art={<Land hero={hero} flat={sky === 'rest'} />}
    />
  )
}

/** The time of each rep, under its own hill. More than eight don't fit: the table has them. */
export function RepLabels({ hero }: { hero: Hero }) {
  if (!hero.reps || hero.reps.length > 8) return null
  return (
    <ol
      aria-label="Time of each rep"
      className="-mx-4 -mt-3 grid text-center font-display num"
      style={{
        gridTemplateColumns: `repeat(${hero.reps.length}, minmax(0, 1fr))`,
        paddingInline: `${REP_EDGE * 100}%`,
      }}
    >
      {hero.reps.map((r, i) => (
        <li key={i}>{r.label}</li>
      ))}
    </ol>
  )
}
