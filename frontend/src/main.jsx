import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import './index.css';
// Theme Kiln + CSS theo khu vực — nạp SAU index.css để thắng cascade (xem spec Kiln).
import './assets/kiln-theme.css';
import './assets/pages/setup.css';
import './assets/pages/runs.css';
import './assets/pages/data.css';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>
);
