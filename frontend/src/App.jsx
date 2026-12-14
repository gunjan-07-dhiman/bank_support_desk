import { NavLink, Route, Routes } from 'react-router-dom'
import Inbox from './pages/Inbox.jsx'
import MessageView from './pages/MessageView.jsx'
import Stats from './pages/Stats.jsx'

export default function App() {
  return (
    <div className="app">
      <header className="topbar">
        <span className="brand">Bank Support Desk</span>
        <nav>
          <NavLink to="/" end>Inbox</NavLink>
          <NavLink to="/stats">Daily counts</NavLink>
        </nav>
        <span className="demo-note">Demo · made-up messages only</span>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Inbox />} />
          <Route path="/messages/:id" element={<MessageView />} />
          <Route path="/stats" element={<Stats />} />
        </Routes>
      </main>
    </div>
  )
}
