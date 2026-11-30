import { useEffect, useState } from 'react'
import { CalendarDays, MessageSquareText, Sunrise, TrendingUp, type LucideIcon } from 'lucide-react'
import TodayScreen from './screens/Today'
import Placeholder from './screens/Placeholder'

type Tab = 'today' | 'plan' | 'progress' | 'coach'

const TABS: { id: Tab; label: string; icon: LucideIcon }[] = [
  { id: 'today', label: 'Today', icon: Sunrise },
  { id: 'plan', label: 'Plan', icon: CalendarDays },
  { id: 'progress', label: 'Progress', icon: TrendingUp },
  { id: 'coach', label: 'Coach', icon: MessageSquareText },
]

function fromHash(): Tab {
  const id = window.location.hash.replace('#', '')
  return TABS.some((t) => t.id === id) ? (id as Tab) : 'today'
}

export default function App() {
  const [tab, setTab] = useState<Tab>(fromHash)

  // The tab lives in the URL hash, so Android's back gesture moves between tabs.
  useEffect(() => {
    const onNav = () => setTab(fromHash())
    window.addEventListener('popstate', onNav)
    window.addEventListener('hashchange', onNav)
    return () => {
      window.removeEventListener('popstate', onNav)
      window.removeEventListener('hashchange', onNav)
    }
  }, [])

  const go = (id: Tab) => {
    if (id === tab) {
      window.scrollTo({ top: 0, behavior: 'smooth' })
      return
    }
    window.history.pushState(null, '', id === 'today' ? window.location.pathname : `#${id}`)
    setTab(id)
    window.scrollTo({ top: 0 })
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[640px]">
      <main className="px-4 pt-[max(1rem,env(safe-area-inset-top))] pb-[calc(88px+env(safe-area-inset-bottom))]">
        {tab === 'today' ? <TodayScreen /> : null}
        {tab === 'plan' ? (
          <Placeholder title="Plan" text="The week, the full program and sending it to your calendar come in the next step." />
        ) : null}
        {tab === 'progress' ? (
          <Placeholder title="Progress" text="Pace trend, fitness and your race prediction come in a later step." />
        ) : null}
        {tab === 'coach' ? (
          <Placeholder title="Coach" text="The weekly review moves here in a later step." />
        ) : null}
      </main>
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 border-t border-hairline bg-night/95 backdrop-blur pb-[env(safe-area-inset-bottom)]"
      >
        <ul className="mx-auto grid max-w-[640px] grid-cols-4">
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = id === tab
            return (
              <li key={id}>
                <button
                  type="button"
                  onClick={() => go(id)}
                  aria-current={active ? 'page' : undefined}
                  className={`flex h-16 w-full flex-col items-center justify-center gap-1 ${active ? 'text-ink' : 'text-muted'}`}
                >
                  <Icon aria-hidden className={`size-6 ${active ? 'text-sunrise' : ''}`} strokeWidth={active ? 2.4 : 2} />
                  <span className={`text-[0.8125rem] ${active ? 'font-semibold' : 'font-medium'}`}>{label}</span>
                </button>
              </li>
            )
          })}
        </ul>
      </nav>
    </div>
  )
}
