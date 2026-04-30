import React from 'react'
import { BrowserRouter } from 'react-router-dom'
import ChatLayout from './components/Layout.jsx'

function App() {
  return (
    <BrowserRouter>
      <ChatLayout />
    </BrowserRouter>
  )
}

export default App
