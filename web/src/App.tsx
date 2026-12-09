import { useEffect, useState } from 'react'
import Talk from './screens/Talk'
import Dashboard from './screens/Dashboard'
import Requests from './screens/Requests'
import Stock from './screens/Stock'
import People from './screens/People'
import Billing from './screens/Billing'
import Settings from './screens/Settings'
import Modules from './screens/Modules'
import Business from './screens/Business'

type Page = 'Home' | 'Billing' | 'Stock' | 'Requests' | 'People' | 'Business' | 'Modules' | 'Settings'
// Line icons (24px grid, drawn with currentColor) so they follow the tab's text colour.
const icons: Record<Page | 'Talk', React.ReactNode> = {
  Home: <><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/></>,
  Talk: <><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/></>,
  Billing: <><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h3"/></>,
  Stock: <><path d="M3 7.5 12 3l9 4.5-9 4.5z"/><path d="M3 7.5v9L12 21l9-4.5v-9"/><path d="M12 12v9"/></>,
  Requests: <><path d="M9 4h6v3H9z"/><path d="M9 5.5H6V21h12V5.5h-3"/><path d="M9 12h6M9 16h4"/></>,
  People: <><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18.5 14.5A6.5 6.5 0 0 1 21.5 20"/></>,
  Business: <><path d="M3 20V10h4v10M10 20V4h4v16M17 20v-7h4v7"/><path d="M2 20h20"/></>,
  Modules: <><rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="3" width="8" height="8" rx="1.5"/><rect x="3" y="13" width="8" height="8" rx="1.5"/><rect x="13" y="13" width="8" height="8" rx="1.5"/></>,
  Settings: <><circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M2.5 12h3M18.5 12h3M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1"/></>,
}
const tabs: (Page | 'Talk')[] = ['Home', 'Talk', 'Billing', 'Stock', 'Requests', 'People', 'Business', 'Modules', 'Settings']

export default function App() {
  const [active, setActive] = useState<Page>('Home')
  const [talkOpen, setTalkOpen] = useState(true)  // voice first: Talk is open when the app starts
  const [recordingRequest, setRecordingRequest] = useState(0)
  const page = active === 'Home' ? <Dashboard onNavigate={setActive} onTalk={() => setTalkOpen(true)} />
    : active === 'Billing' ? <Billing />
    : active === 'Stock' ? <Stock />
    : active === 'Requests' ? <Requests />
    : active === 'People' ? <People /> : active === 'Business' ? <Business /> : active === 'Modules' ? <Modules /> : <Settings onBack={() => setActive('Home')} />

  useEffect(() => {
    function onShortcut(event: KeyboardEvent) {
      const target = event.target
      const isTyping = target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))
      if (event.code !== 'Space' || !event.shiftKey || event.repeat || isTyping) return
      event.preventDefault()
      setTalkOpen(true)
      setRecordingRequest(value => value + 1)
    }
    window.addEventListener('keydown', onShortcut)
    return () => window.removeEventListener('keydown', onShortcut)
  }, [])

  return <main className={`app-shell ${talkOpen ? 'talk-open' : ''}`}>
    <header className="app-header">
      <div className="brand-mark" aria-hidden="true">ம</div>
      <div className="brand-copy"><h1>Munshi</h1><p>Your shop, in your words</p></div>
      <button className="header-talk" onClick={() => setTalkOpen(true)} aria-label="Open Talk with Munshi">Talk to Munshi</button>
      <button className="header-settings" aria-current={active === 'Settings' ? 'page' : undefined} onClick={() => setActive('Settings')}>Settings</button>
    </header>
    <div className="screen-content" key={active}>{page}</div>
    <nav className="bottom-nav" aria-label="Main navigation">{tabs.map(name => { const selected = name === 'Talk' ? talkOpen : active === name; return <button key={name} className={selected ? 'active' : ''} aria-current={selected ? 'page' : undefined} onClick={() => name === 'Talk' ? setTalkOpen(true) : setActive(name)}><svg className="nav-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg><span>{name}</span></button> })}</nav>
    <div className="talk-overlay" role="dialog" aria-modal="false" hidden={!talkOpen} aria-label="Talk to Munshi"><div className="overlay-heading"><strong>Talk to Munshi</strong><button onClick={() => setTalkOpen(false)} aria-label="Close Talk">Close</button></div><Talk active={talkOpen} recordingRequest={recordingRequest} /></div>
  </main>
}
