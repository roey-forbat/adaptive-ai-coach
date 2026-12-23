import { useEffect, useId, type ReactNode } from 'react'
import { filled, mesas, repRidge, REP_EDGE, ridge, RIDGE_H, titleSize, W } from '../lib/horizon'
import type { Hero, Hill } from '../lib/types'

/**
 * The top of Today (DESIGN.md, "Horizon"): the sky says when and how things are, the hills say
 * what the session is. The drawing repeats what the words next to it say, so it has a short
 * label and carries nothing alone.
 */
export type SkyName = 'dawn' | 'day' | 'rose' | 'rest' | 'cloud'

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

const NIGHT = '#0b1020'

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

export default function Horizon({ hero, sky, top }: { hero: Hero; sky: SkyName; top: ReactNode }) {
  const { rings, far } = SKY[sky]
  const label = useId()
  useStatusBar(rings[0]![2])
  return (
    <section
      aria-labelledby={label}
      className="relative -mx-4 -mt-[max(1rem,env(safe-area-inset-top))] overflow-hidden"
      style={{ background: rings[0]![2] }}
    >
      <svg aria-hidden viewBox={`0 0 ${W} 400`} preserveAspectRatio="xMidYMax slice" className="absolute inset-0 size-full">
        {rings.map(([rx, ry, c]) => (
          <ellipse key={c} cx="215" cy="400" rx={rx} ry={ry} fill={c} />
        ))}
      </svg>
      <svg
        role="img"
        aria-label={describe(hero)}
        viewBox={`0 0 ${W} ${RIDGE_H}`}
        preserveAspectRatio="none"
        className="absolute -inset-x-px -bottom-px w-[calc(100%+2px)]"
        style={{ height: RIDGE_H }}
      >
        {far ? (
          <path
            d="M0 100C40 78 70 100 110 92S190 110 240 96S330 66 390 90V130H0Z"
            fill={far}
          />
        ) : null}
        <Land hero={hero} flat={sky === 'rest'} />
      </svg>
      <div className="relative flex min-h-[25rem] flex-col px-4 pt-[max(1rem,env(safe-area-inset-top))] pb-[8.75rem]">
        {top}
        <h1
          id={label}
          className="mt-3 font-display leading-[0.95] tracking-[-0.01em] text-balance num"
          style={{ fontSize: titleSize(hero.title) }}
        >
          {hero.title}
        </h1>
        {hero.sub ? <p className="mt-2 text-[1.375rem] leading-[1.3] font-medium">{hero.sub}</p> : null}
      </div>
    </section>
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
