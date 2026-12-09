import { useEffect, useState } from 'react'
import Talk from './screens/Talk'
import Dashboard from './screens/Dashboard'
import Requests from './screens/Requests'
import Stock from './screens/Stock'
import People from './screens/People'
import Billing from './screens/Billing'
import Settings from './screens/Settings'
import Modules, { type ModuleArea } from './screens/Modules'
import Business from './screens/Business'
import Transactions from './screens/Transactions'

type Page = 'Home' | 'Billing' | 'Stock' | 'Requests' | 'People' | 'Customers' | 'Suppliers' | 'Business' | 'Intelligence' | 'Transactions' | 'Catalogue' | 'Product information' | 'Purchases' | 'Payments & credit' | 'Import & export' | 'Reminders' | 'Audit logs' | 'Settings'
type Destination = Page | 'Talk'
// Line icons (24px grid, drawn with currentColor) so they follow the tab's text colour.
const icons: Record<Page | 'Talk', React.ReactNode> = {
  Home: <><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/></>,
  Talk: <><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/></>,
  Billing: <><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h3"/></>,
  Stock: <><path d="M3 7.5 12 3l9 4.5-9 4.5z"/><path d="M3 7.5v9L12 21l9-4.5v-9"/><path d="M12 12v9"/></>,
  Requests: <><path d="M9 4h6v3H9z"/><path d="M9 5.5H6V21h12V5.5h-3"/><path d="M9 12h6M9 16h4"/></>,
  People: <><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18.5 14.5A6.5 6.5 0 0 1 21.5 20"/></>,
  Customers: <><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18.5 14.5A6.5 6.5 0 0 1 21.5 20"/></>,
  Suppliers: <><path d="M3 7h11v11H3zM14 11h4l3 3v4h-7z"/><circle cx="7" cy="19" r="1.5"/><circle cx="18" cy="19" r="1.5"/></>,
  Business: <><path d="M3 20V10h4v10M10 20V4h4v16M17 20v-7h4v7"/><path d="M2 20h20"/></>,
  Intelligence: <><path d="M3 20V10h4v10M10 20V4h4v16M17 20v-7h4v7"/><path d="M2 20h20"/></>,
  Transactions: <><path d="M4 7h16M4 12h10M4 17h16"/><circle cx="18" cy="12" r="2"/></>,
  Catalogue: <><path d="M4 5h16v15H4z"/><path d="M8 5V3h8v2M8 10h8M8 14h8"/></>,
  'Product information': <><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></>,
  Purchases: <><path d="M3 4h2l2 12h11l3-8H6"/><circle cx="9" cy="20" r="1"/><circle cx="17" cy="20" r="1"/></>,
  'Payments & credit': <><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h4"/></>,
  'Import & export': <><path d="M12 3v12M7 8l5-5 5 5M5 14v6h14v-6"/></>,
  Reminders: <><path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/></>,
  'Audit logs': <><path d="M5 3h14v18H5zM8 8h8M8 12h8M8 16h5"/></>,
  Settings: <><circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M2.5 12h3M18.5 12h3M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1"/></>,
}
const pages: Page[] = ['Home', 'Catalogue', 'Product information', 'Suppliers', 'Customers', 'Purchases', 'Stock', 'Billing', 'Transactions', 'Intelligence', 'Requests', 'Reminders', 'Import & export', 'Audit logs', 'Payments & credit', 'Settings']
const tabs: Destination[] = ['Home', 'Talk', 'Billing', 'Stock', 'Requests']
const moduleAreas: Partial<Record<Page, ModuleArea>> = { Catalogue: 'catalogue', 'Product information': 'product-info', Purchases: 'purchases', 'Payments & credit': 'payments', 'Import & export': 'data', Reminders: 'reminders', 'Audit logs': 'logs' }
const navGroups: { label: string; destinations: Destination[] }[] = [
  { label: 'Workspace', destinations: ['Home', 'Talk'] },
  { label: 'Records', destinations: ['Catalogue', 'Product information', 'Suppliers', 'Customers'] },
  { label: 'Operations', destinations: ['Purchases', 'Stock', 'Billing', 'Transactions', 'Requests', 'Intelligence', 'Reminders'] },
  { label: 'Manage', destinations: ['Payments & credit', 'Import & export', 'Audit logs', 'Settings'] },
]
const slug = (page: Page) => page.toLowerCase().replace(/[^a-z0-9]+/g, '-')
const pageFromHash = (): Page => window.location.hash === '#people' ? 'Customers' : window.location.hash === '#business' ? 'Intelligence' : pages.find(name => `#${slug(name)}` === window.location.hash) ?? 'Home'

export default function App() {
  const [active, setActive] = useState<Page>(pageFromHash)
  const [talkOpen, setTalkOpen] = useState(true)  // voice first: Talk is open when the app starts
  const [recordingRequest, setRecordingRequest] = useState(0)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  function navigate(page: Page) {
    const destination = page === 'People' ? 'Customers' : page === 'Business' ? 'Intelligence' : page
    setActive(destination)
    const hash = `#${slug(destination)}`
    if (window.location.hash !== hash) window.history.pushState(null, '', hash)
    const compactLayout = typeof window.matchMedia === 'function' && window.matchMedia('(max-width: 899px)').matches
    if (compactLayout) setTalkOpen(false)
    setMobileMenuOpen(false)
  }
  const page = active === 'Home' ? <Dashboard onNavigate={navigate} onTalk={() => setTalkOpen(true)} />
    : active === 'Billing' ? <Billing />
    : active === 'Stock' ? <Stock />
    : active === 'Requests' ? <Requests />
    : active === 'People' || active === 'Customers' || active === 'Suppliers' ? <People initialKind={active === 'Suppliers' ? 'suppliers' : 'customers'} onKindChange={kind => navigate(kind === 'suppliers' ? 'Suppliers' : 'Customers')} />
    : active === 'Business' || active === 'Intelligence' ? <Business />
    : active === 'Transactions' ? <Transactions />
    : active === 'Settings' ? <Settings onBack={() => navigate('Home')} />
    : <Modules standalone initialArea={moduleAreas[active]} />

  useEffect(() => {
    const syncPage = () => setActive(pageFromHash())
    window.addEventListener('popstate', syncPage)
    window.addEventListener('hashchange', syncPage)
    return () => {
      window.removeEventListener('popstate', syncPage)
      window.removeEventListener('hashchange', syncPage)
    }
  }, [])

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
      <div className="brand-copy"><h1>Munshi</h1><p>Hardware shop management</p></div>
      <button className="header-talk" onClick={() => setTalkOpen(true)} aria-label="Open Talk with Munshi"><svg className="nav-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg><span>Talk to Munshi</span></button>
      <button className="header-settings" aria-label="Settings" aria-current={active === 'Settings' ? 'page' : undefined} onClick={() => navigate('Settings')}><svg className="nav-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.7 2.9-.2-.1a1.7 1.7 0 0 0-1.8 0l-.2.1h-3.4l-.1-.2a1.7 1.7 0 0 0-1.5-.9 1.7 1.7 0 0 0-1.5.9l-.1.2H6l-1.7-2.9.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3V9l.2-.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.2L6 3h3.3l.1.2a1.7 1.7 0 0 0 3 0l.1-.2h3.4l.2.1a1.7 1.7 0 0 0 1.8 0l.2-.1 1.7 2.9-.1.2a1.7 1.7 0 0 0-.3 1.8 1.7 1.7 0 0 0 1.5 1l.2.1v5l-.2.1a1.7 1.7 0 0 0-1.5.9Z"/></svg><span>Settings</span></button>
      <button className="mobile-menu-button" aria-label="More" aria-expanded={mobileMenuOpen} onClick={() => setMobileMenuOpen(value => !value)}><svg className="nav-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 6h16M4 12h16M4 18h16" /></svg></button>
    </header>
    <nav className="side-nav" aria-label="Workspace navigation">{navGroups.map(group => <section className="side-nav-group" key={group.label}><h2>{group.label}</h2>{group.destinations.map(name => {
      const selected = name !== 'Talk' && active === name
      const talkSelected = name === 'Talk' && talkOpen
      return <button key={name} className={selected ? 'active' : talkSelected ? 'talk-open' : ''} aria-current={selected ? 'page' : undefined} aria-pressed={name === 'Talk' ? talkOpen : undefined} onClick={() => name === 'Talk' ? setTalkOpen(true) : navigate(name)}><svg className="nav-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg><span>{name}</span></button>
    })}</section>)}</nav>
    {mobileMenuOpen && <><button className="mobile-menu-backdrop" aria-label="Close menu" onClick={() => setMobileMenuOpen(false)} /><nav className="mobile-drawer" aria-label="All screens">{pages.map(name => <button key={name} className={active === name ? 'active' : ''} aria-current={active === name ? 'page' : undefined} onClick={() => navigate(name)}>{name}</button>)}</nav></>}
    <div className="screen-content" key={active}>{page}</div>
    <nav className="bottom-nav" aria-label="Main navigation">{tabs.map(name => { const selected = name === 'Talk' ? talkOpen : active === name; return <button key={name} className={selected ? 'active' : ''} aria-current={selected ? 'page' : undefined} onClick={() => name === 'Talk' ? setTalkOpen(true) : navigate(name)}><svg className="nav-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg><span>{name}</span></button> })}</nav>
    <div className="talk-overlay" role="dialog" aria-modal="false" hidden={!talkOpen} aria-label="Talk to Munshi"><div className="overlay-heading"><strong>Talk to Munshi</strong><button onClick={() => setTalkOpen(false)} aria-label="Close Talk">Close</button></div><Talk active={talkOpen} recordingRequest={recordingRequest} /></div>
  </main>
}
