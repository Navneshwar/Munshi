import { useState } from 'react'
import Talk from './screens/Talk'
import Today from './screens/Today'
import Requests from './screens/Requests'
import Stock from './screens/Stock'
import Settings from './screens/Settings'
import Business from './screens/Business'

const tabs = [
  { name: 'Talk', icon: '◉', screen: <Talk /> },
  { name: 'Today', icon: '☼', screen: <Today /> },
  { name: 'Requests', icon: '♡', screen: <Requests /> },
  { name: 'Stock', icon: '▤', screen: <Stock /> },
  { name: 'More', icon: '···', screen: <Business /> },
]

export default function App() {
  const [active, setActive] = useState('Talk')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const tab = tabs.find(item => item.name === active)!
  return <main className="app-shell">
    <header className="app-header"><div className="brand-mark">ம</div><div><h1>Munshi</h1><p>Your shop, in your words</p></div><button className="header-settings" aria-label={settingsOpen ? 'Close settings' : 'Open settings'} onClick={() => setSettingsOpen(value => !value)}>{settingsOpen ? 'Back' : 'Settings'}</button></header>
    <div className="screen-content" key={settingsOpen ? 'settings' : tab.name}>{settingsOpen ? <Settings onBack={() => setSettingsOpen(false)} /> : tab.screen}</div>
    <nav className="bottom-nav" aria-label="Main navigation">{tabs.map(item => <button key={item.name} className={active === item.name && !settingsOpen ? 'active' : ''} aria-current={active === item.name && !settingsOpen ? 'page' : undefined} onClick={() => { setSettingsOpen(false); setActive(item.name) }}><span className="nav-icon" aria-hidden="true">{item.icon}</span><span>{item.name}</span></button>)}</nav>
  </main>
}
