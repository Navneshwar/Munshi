import { useEffect, useRef, useState } from 'react'
import Talk from './screens/Talk'
import Dashboard from './screens/Dashboard'
import Requests from './screens/Requests'
import Stock from './screens/Stock'
import People from './screens/People'
import Billing from './screens/Billing'
import Settings from './screens/Settings'
import Help from './screens/Help'
import Tutorial, { type TourPlace } from './components/Tutorial'
import { Icon } from './components/ui'
import Modules, { type ModuleArea } from './screens/Modules'
import Business from './screens/Business'
import Transactions from './screens/Transactions'
import Finance from './screens/Finance'
import ProductInfo from './screens/ProductInfo'
import type { RecordId } from './api'

type Page =
  | 'Home'
  | 'Billing'
  | 'Stock'
  | 'Requests'
  | 'People'
  | 'Customers'
  | 'Suppliers'
  | 'Business'
  | 'Intelligence'
  | 'Transactions'
  | 'Catalogue'
  | 'Product information'
  | 'Purchases'
  | 'Payments & credit'
  | 'Finance'
  | 'Import & export'
  | 'Reminders'
  | 'Audit logs'
  | 'Settings'
  | 'Help'

type Destination = Page | 'Talk'

// Line icons (24px grid, drawn with currentColor) so they follow the tab's text colour.
const icons: Record<Page | 'Talk', React.ReactNode> = {
  Home: <><path d="M3 10.5 12 3l9 7.5" /><path d="M5 9.5V21h14V9.5" /><path d="M10 21v-6h4v6" /></>,
  Talk: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0" /><path d="M12 18v3" /></>,
  Billing: <><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z" /><path d="M9 8h6M9 12h6M9 16h3" /></>,
  Stock: <><path d="M3 7.5 12 3l9 4.5-9 4.5z" /><path d="M3 7.5v9L12 21l9-4.5v-9" /><path d="M12 12v9" /></>,
  Requests: <><path d="M9 4h6v3H9z" /><path d="M9 5.5H6V21h12V5.5h-3" /><path d="M9 12h6M9 16h4" /></>,
  People: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0" /><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18.5 14.5A6.5 6.5 0 0 1 21.5 20" /></>,
  Customers: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0" /><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18.5 14.5A6.5 6.5 0 0 1 21.5 20" /></>,
  Suppliers: <><path d="M3 7h11v11H3zM14 11h4l3 3v4h-7z" /><circle cx="7" cy="19" r="1.5" /><circle cx="18" cy="19" r="1.5" /></>,
  Business: <><path d="M3 20V10h4v10M10 20V4h4v16M17 20v-7h4v7" /><path d="M2 20h20" /></>,
  Intelligence: <><path d="M3 20V10h4v10M10 20V4h4v16M17 20v-7h4v7" /><path d="M2 20h20" /></>,
  Transactions: <><path d="M4 7h16M4 12h10M4 17h16" /><circle cx="18" cy="12" r="2" /></>,
  Catalogue: <><path d="M4 5h16v15H4z" /><path d="M8 5V3h8v2M8 10h8M8 14h8" /></>,
  'Product information': <><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></>,
  Purchases: <><path d="M3 4h2l2 12h11l3-8H6" /><circle cx="9" cy="20" r="1" /><circle cx="17" cy="20" r="1" /></>,
  'Payments & credit': <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 10h18M7 15h4" /></>,
  Finance: <><circle cx="12" cy="12" r="9" /><path d="M15.5 8.5c-.7-.7-1.8-1-3-1-1.8 0-3 .8-3 2s1.2 1.8 3 2 3 .8 3 2-1.2 2-3 2c-1.2 0-2.3-.3-3-1M12.5 6v12" /></>,
  'Import & export': <><path d="M12 3v12M7 8l5-5 5 5M5 14v6h14v-6" /></>,
  Reminders: <><path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" /></>,
  'Audit logs': <><path d="M5 3h14v18H5zM8 8h8M8 12h8M8 16h5" /></>,
  Help: <><circle cx="12" cy="12" r="9" /><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17h.01" /></>,
  Settings: <><circle cx="12" cy="12" r="3" /><path d="M12 2.5v3M12 18.5v3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M2.5 12h3M18.5 12h3M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1" /></>,
}

const pages: Page[] = [
  'Home',
  'Catalogue',
  'Product information',
  'Suppliers',
  'Customers',
  'Purchases',
  'Stock',
  'Billing',
  'Transactions',
  'Intelligence',
  'Requests',
  'Reminders',
  'Import & export',
  'Audit logs',
  'Payments & credit',
  'Finance',
  'Settings',
  'Help',
]

const tabs: Destination[] = ['Home', 'Talk', 'Billing', 'Stock', 'Requests']

const moduleAreas: Partial<Record<Page, ModuleArea>> = {
  Catalogue: 'catalogue',
  Purchases: 'purchases',
  'Payments & credit': 'payments',
  'Import & export': 'data',
  Reminders: 'reminders',
  'Audit logs': 'logs',
}

// Pages that share one screen: the first is the side-menu entry, the others are sections on the same screen.
// No sub-tabs: the page that was asked for is shown first, the rest follow below it.
const sections: Page[][] = [
  ['Stock', 'Product information', 'Catalogue'],
  ['Customers', 'Suppliers', 'Purchases'],
  ['Requests', 'Reminders'],
  ['Intelligence', 'Finance'],
  ['Settings', 'Import & export', 'Audit logs'],
]

const sectionOf = (page: Page) => sections.find(group => group.includes(page)) ?? [page]

// The business report opens from Home, so Home stays highlighted there.
const menuEntry = (page: Page): Page => sectionOf(page)[0] === 'Intelligence' ? 'Home' : sectionOf(page)[0]

// Side-menu name, when it differs from the page's own name.
const sectionLabels: Partial<Record<Destination, string>> = {
  Stock: 'Items',
  Customers: 'People',
  Requests: 'Follow-ups',
  'Payments & credit': 'Credit',
}

const navGroups: { label: string; destinations: Destination[] }[] = [
  { label: 'Workspace', destinations: ['Home', 'Talk', 'Stock', 'Billing'] },
  { label: 'People', destinations: ['Customers', 'Requests'] },
  { label: 'Money', destinations: ['Payments & credit', 'Transactions'] },
  { label: 'Manage', destinations: ['Settings', 'Help'] },
]

const navLabels: Record<Destination, string> = {
  Home: 'Dashboard',
  Talk: 'Talk with Munshi',
  Billing: 'Billing',
  Stock: 'Inventory',
  Requests: 'Requests',
  People: 'People',
  Customers: 'Customers',
  Suppliers: 'Suppliers',
  Business: 'Business report',
  Intelligence: 'Business report',
  Transactions: 'Transactions',
  Catalogue: 'Catalogue',
  'Product information': 'Product info',
  Purchases: 'Purchasing',
  'Payments & credit': 'Credit & payments',
  Finance: 'Capital & P&L',
  'Import & export': 'Import & export',
  Reminders: 'Reminders',
  'Audit logs': 'Audit Logs',
  Settings: 'Settings',
  Help: 'Help',
}

// Everyday words people type when looking for a tab; matched with the tab's own label.
const navKeywords: Partial<Record<Destination, string>> = {
  Home: 'home briefing today summary',
  Talk: 'voice speak mic ask',
  Stock: 'stock godown showcase move shortage',
  Catalogue: 'items products price',
  Billing: 'bill sale invoice gst',
  Purchases: 'purchase supplier bill receive',
  Requests: 'illa turned away callback waiting',
  'Payments & credit': 'udhaar credit payment receipt balance',
  Intelligence: 'business sales report analytics',
  Finance: 'capital profit loss expense',
  'Import & export': 'csv excel upload download',
  'Audit logs': 'history activity log',
  Settings: 'shop account login colour color theme voice',
  Help: 'help tutorial tour faq support question',
}

// Shown when the mouse rests on a menu entry.
const navHints: Partial<Record<Destination, string>> = {
  Home: 'Today: sales, customers waiting, callbacks and what to reorder',
  Talk: 'Speak or type one sentence; Munshi reads it back before saving (Shift+Space)',
  Stock: 'Showcase and godown stock for every item',
  Billing: 'Make bills and see bill history',
  Customers: 'Customers and suppliers, with their phone numbers',
  Requests: 'Customers turned away and who to call back',
  'Payments & credit': 'Udhaar: what customers owe and payments received',
  Transactions: 'Every bill, purchase and payment in one list',
  Settings: 'Shop profile, rules, voice, colours and your data',
  Help: 'Tour, example sentences and answers',
}

const matchesPage = (page: Destination, query: string) => {
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const text = `${sectionLabels[page] ?? ''} ${navLabels[page]} ${page} ${navKeywords[page] ?? ''}`.toLowerCase()
  return words.every(word => text.includes(word))
}

const pagesUnder = (name: Destination): Destination[] => name === 'Talk' ? [name] : pages.filter(page => menuEntry(page) === name)

// A menu entry matches when any page on its screen does.
const matchesNav = (name: Destination, query: string) => pagesUnder(name).some(page => matchesPage(page, query))

const slug = (page: Page) => page.toLowerCase().replace(/[^a-z0-9]+/g, '-')

const pageFromHash = (): Page =>
  window.location.hash === '#people'
    ? 'Customers'
    : window.location.hash === '#business'
      ? 'Intelligence'
      : pages.find(name => `#${slug(name)}` === window.location.hash) ?? 'Home'

export default function App() {
  const [active, setActive] = useState<Page>(pageFromHash)
  const [talkOpen, setTalkOpen] = useState(false)
  const [navQuery, setNavQuery] = useState('')
  const [voiceRevision, setVoiceRevision] = useState(0)
  const [talkRatio, setTalkRatio] = useState(0.5)
  const [purchaseProductId, setPurchaseProductId] = useState<RecordId | null>(null)
  const [detailId, setDetailId] = useState<RecordId | null>(null)
  const [creditTarget, setCreditTarget] = useState<{ kind: 'customer' | 'supplier'; id?: RecordId } | null>(null)
  const [tourOpen, setTourOpen] = useState(false)

  const workspaceRef = useRef<HTMLDivElement>(null)

  const resizeHandleWidth = 8
  const minimumPanelWidth = 320

  function availableWorkspaceWidth() {
    const workspace = workspaceRef.current
    const measuredWidth =
      workspace?.getBoundingClientRect().width ||
      workspace?.clientWidth ||
      Math.max(1, window.innerWidth - 215)

    return Math.max(1, measuredWidth - resizeHandleWidth)
  }

  function clampTalkRatio(value: number) {
    const available = availableWorkspaceWidth()
    const minimumRatio = Math.min(0.5, minimumPanelWidth / available)

    return Number(
  Math.max(minimumRatio, Math.min(1 - minimumRatio, value)).toFixed(4)
)
  }

  function resizeTalk(clientX: number) {
    const workspace = workspaceRef.current
    if (!workspace) return

    const bounds = workspace.getBoundingClientRect()
    const available = Math.max(1, bounds.width - resizeHandleWidth)

    // Talk is on the left; measure its width from the workspace's left edge.
    const talkPanelWidth = clientX - bounds.left - resizeHandleWidth / 2
    setTalkRatio(clampTalkRatio(talkPanelWidth / available))
  }

  const [recordingRequest, setRecordingRequest] = useState(0)
  const [cancelRecordingRequest, setCancelRecordingRequest] = useState(0)

  function navigate(page: Page) {
    const destination =
      page === 'People'
        ? 'Customers'
        : page === 'Business'
          ? 'Intelligence'
          : page

    setActive(destination)
    if (destination !== 'Purchases') setPurchaseProductId(null)

    const hash = `#${slug(destination)}`

    if (window.location.hash !== hash) {
      window.history.pushState(null, '', hash)
    }

  }

  function openCredit(kind: 'customer' | 'supplier', id?: RecordId) {
    setCreditTarget({ kind, id })
    navigate('Payments & credit')
  }

  const modules = (name: Page) => (
    <Modules standalone initialArea={moduleAreas[name]} initialProductId={name === 'Purchases' ? purchaseProductId : null} initialCreditTarget={name === 'Payments & credit' ? creditTarget : null} onNavigate={navigate} />
  )

  const people = (
    <People
      initialKind={active === 'Customers' ? 'customers' : 'suppliers'}
      onOpenCredit={openCredit}
      onKindChange={kind => navigate(kind === 'suppliers' ? 'Suppliers' : 'Customers')}
    />
  )

  // Every section a shared screen can show; a missing entry is not shown (Purchases only with suppliers, Product information only when asked).
  const parts: Partial<Record<Page, React.ReactNode>> = {
    Stock: <Stock onPurchase={productId => { setPurchaseProductId(productId); navigate('Purchases') }} onDetails={productId => { setDetailId(productId); navigate('Product information') }} />,
    ...(active === 'Product information' ? {
      'Product information': (
        <section className="data-screen">
          <div className="screen-heading"><div><span className="eyebrow">ITEM DETAILS</span><h2>Product information</h2></div><button className="refresh" onClick={() => navigate('Stock')}>Close</button></div>
          <ProductInfo productId={detailId} />
        </section>
      ),
    } : {}),
    Catalogue: modules('Catalogue'),
    ...(active === 'Customers' ? { Customers: people } : { Suppliers: people, Purchases: modules('Purchases') }),
    Requests: <Requests />,
    Reminders: modules('Reminders'),
    Intelligence: <Business />,
    Finance: <Finance />,
    Settings: <Settings onBack={() => navigate('Home')} />,
    'Import & export': modules('Import & export'),
    'Audit logs': modules('Audit logs'),
  }

  const group = sectionOf(active)
  const page =
    active === 'Home'
      ? <Dashboard onNavigate={navigate} onOpenBalance={kind => openCredit(kind)} onStartTour={() => setTourOpen(true)} />
      : active === 'Help'
        ? <Help onStartTour={() => setTourOpen(true)} onBack={() => navigate('Home')} />
      : active === 'Billing'
        ? <Billing />
        : active === 'Transactions'
          ? <Transactions />
          : group.length === 1
            ? modules(active)
            : (
              <div className="data-screen stacked-screens">
                {[active, ...group.filter(name => name !== active)].filter(name => parts[name]).map(name => (
                  <div id={slug(name)} key={name}>{parts[name]}</div>
                ))}
              </div>
            )

  // A new tab starts at its top; with Talk docked the panels wrapper is what scrolls, and it is not remounted.
  useEffect(() => {
    workspaceRef.current?.scrollTo?.(0, 0)
    document.querySelector('.stacked-screens')?.scrollTo?.(0, 0)
  }, [active, detailId])

  // On a phone the tab bar scrolls sideways: keep the open tab in view.
  useEffect(() => {
    document.querySelector('[aria-current="page"]')?.scrollIntoView?.({ block: 'nearest', inline: 'center' })
  }, [active])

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

      const isTyping =
        target instanceof HTMLElement &&
        (
          target.isContentEditable ||
          /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)
        )

      if (event.code !== 'Space' || event.repeat || isTyping) return

      const toggleRecording =
        event.shiftKey && !event.ctrlKey && !event.altKey

      const cancelRecording =
        event.ctrlKey && !event.shiftKey && !event.altKey

      if (!toggleRecording && !cancelRecording) return

      event.preventDefault()

      if (toggleRecording) {
        setTalkOpen(true)
        setRecordingRequest(value => value + 1)
      } else if (talkOpen) {
        setCancelRecordingRequest(value => value + 1)
      }
    }

    window.addEventListener('keydown', onShortcut)

    return () => window.removeEventListener('keydown', onShortcut)
  }, [talkOpen])

  const talkGrow = Number(talkRatio.toFixed(4))
  const screenGrow = Number((1 - talkGrow).toFixed(4))

  // One search box, rendered twice: in the sidebar (desktop) and as a header button (phones). CSS shows one per size.
  const tabSearch = (className: string) => (
    <div className={className}>
      <input
        type="search"
        aria-label="Search tabs"
        placeholder="Search tabs"
        value={navQuery}
        onChange={event => setNavQuery(event.target.value)}
        onKeyDown={event => {
          if (event.key === 'Escape') setNavQuery('')
          if (event.key !== 'Enter') return
          const first = navGroups.flatMap(group => group.destinations).find(name => matchesNav(name, navQuery))
          if (!first) return
          if (first === 'Talk') setTalkOpen(true)
          else navigate((pagesUnder(first).find(page => matchesPage(page, navQuery)) ?? first) as Page)
          setNavQuery('')
        }}
      />
    </div>
  )

  return (
    <main
      className={`app-shell ${talkOpen ? 'talk-open' : ''}`}
      style={{
        '--talk-screen-grow': screenGrow,
        '--talk-talk-grow': talkGrow,
      } as React.CSSProperties}
    >
      <header className="app-header">
        <img className="brand-logo" src="/logo.png" alt="" />

        <div className="brand-copy">
          <h1>Munshi</h1>
          <p>Hardware Shop Management</p>
        </div>

        {tabSearch('nav-search header-search')}

        <button
          className="header-help"
          data-tour="Help"
          aria-current={active === 'Help' ? 'page' : undefined}
          title="Help: tour, example sentences and answers"
          onClick={() => navigate('Help')}
        >
          <Icon name="help" size={22} />
          <span>Help</span>
        </button>
      </header>

      <nav className="side-nav" aria-label="Workspace navigation">
        {tabSearch('nav-search side-search')}
        {navQuery.trim() && !navGroups.some(group => group.destinations.some(name => matchesNav(name, navQuery))) && (
          <p className="nav-search-empty" role="status">No tab matches “{navQuery.trim()}”.</p>
        )}
        {navGroups.map(group => ({ ...group, destinations: group.destinations.filter(name => matchesNav(name, navQuery)) }))
          .filter(group => group.destinations.length > 0)
          .map(group => (
          <section className="side-nav-group" key={group.label}>
            <h2>{group.label}</h2>

            {group.destinations.map(name => {
              const selected = name !== 'Talk' && menuEntry(active) === name
              const talkSelected = name === 'Talk' && talkOpen

              return (
                <button
                  key={name}
                  data-tab={tabs.includes(name) ? '' : undefined}
                  className={
                    selected
                      ? 'active'
                      : talkSelected
                        ? 'talk-open'
                        : ''
                  }
                  aria-current={selected ? 'page' : undefined}
                  aria-pressed={name === 'Talk' ? talkOpen : undefined}
                  title={navHints[name]}
                  data-tour={name === 'Help' ? undefined : name}
                  onClick={() =>
                    name === 'Talk'
                      ? setTalkOpen(true)
                      : navigate(name)
                  }
                >
                  <svg
                    className="nav-icon"
                    aria-hidden="true"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    {icons[name]}
                  </svg>
                  <span>{sectionLabels[name] ?? navLabels[name]}</span>
                </button>
              )
            })}
          </section>
        ))}
      </nav>

      <div className="workspace-panels" ref={workspaceRef}>
        <div
          className="talk-overlay"
          role="dialog"
          aria-modal="false"
          hidden={!talkOpen}
          aria-label="Talk to Munshi"
        >
          <div className="overlay-heading">
            <strong>Talk to Munshi</strong>
            <button
              onClick={() => setTalkOpen(false)}
              aria-label="Close Talk"
            >
              Close
            </button>
          </div>

          <Talk
            onNavigate={destination => {
              if (destination === 'Talk') { setTalkOpen(true); return }
              navigate(destination)
              setTalkOpen(false)
            }}
            onChanged={() => setVoiceRevision(value => value + 1)}
            active={talkOpen}
            recordingRequest={recordingRequest}
            cancelRecordingRequest={cancelRecordingRequest}
          />
        </div>

        {talkOpen && (
          <div
            className="talk-resize-handle"
            role="separator"
            aria-label="Resize Talk panel"
            aria-orientation="vertical"
            onPointerDown={event => {
              if (event.pointerType !== 'mouse') return

              event.preventDefault()
              event.currentTarget.setPointerCapture?.(event.pointerId)
              resizeTalk(event.clientX)
            }}
            onPointerMove={event => {
              if (event.pointerType === 'mouse' && event.buttons === 1) {
                resizeTalk(event.clientX)
              }
            }}
          />
        )}

        <div className="screen-content" key={`${sectionOf(active)[0]}-${active === 'Customers' ? 'c' : 's'}-${voiceRevision}`}>
          {page}
        </div>
      </div>
      {tourOpen && <Tutorial onClose={() => setTourOpen(false)} onGo={(place: TourPlace) => place === 'Talk' ? setTalkOpen(true) : navigate(place)} />}
    </main>
  )
}
