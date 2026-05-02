import { createRoot } from 'react-dom/client';
import './index.css';
import App from './App.jsx';

// StrictMode disabled in dev: it double-invokes effects which interferes with
// the /health ping and any one-shot fetch-on-mount logic in the tabs.
createRoot(document.getElementById('root')).render(<App />);
