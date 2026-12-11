import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import AuthGate from './components/AuthGate'
import { DialogProvider } from './components/DialogProvider'
import './style.css'

createRoot(document.getElementById('root')!).render(<React.StrictMode><DialogProvider><AuthGate><App /></AuthGate></DialogProvider></React.StrictMode>)