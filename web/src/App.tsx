import { useState } from 'react'
import Talk from './screens/Talk'
import Today from './screens/Today'
import Requests from './screens/Requests'
import Stock from './screens/Stock'

const tabs = [
  { name: 'Talk', icon: '◉', screen: <Talk /> },
  { name: 'Today', icon: '☼', screen: <Today /> },
  { name: 'Requests', icon: '♡', screen: <Requests /> },
  { name: 'Stock', icon: '▤', screen: <Stock /> },
]

export default function App() {
  const [active, setActive] = useState('Talk')
  const tab = tabs.find(item => item.name === active)!
  return <main className="app-shell">
    <header className="app-header"><div className="brand-mark">ம</div><div><h1>Munshi</h1><p>Your shop, in your words</p></div><span className="header-dot" aria-label="Ready" /></header>
    <div className="screen-content" key={tab.name}>{tab.screen}</div>
    <nav className="bottom-nav" aria-label="Main navigation">{tabs.map(item => <button key={item.name} className={active === item.name ? 'active' : ''} aria-current={active === item.name ? 'page' : undefined} onClick={() => setActive(item.name)}><span className="nav-icon" aria-hidden="true">{item.icon}</span><span>{item.name}</span></button>)}</nav>
  </main>
}
