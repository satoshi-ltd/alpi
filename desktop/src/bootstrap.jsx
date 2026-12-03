import React from "react";
import ReactDOM from "react-dom/client";
import "./styles/fonts.css";
import "./styles/tokens.css";
import "./styles/reset.css";
import "./styles/design-system.css";
import App from "./App.jsx";
import ErrorBoundary from "./primitives/ErrorBoundary.jsx";
import { NotificationProvider } from "./primitives/Notification.jsx";
import { applyStored as applyStoredTheme } from "./lib/theme.js";
import { installZoomShortcuts } from "./lib/zoom.js";
import { installInputModality } from "./lib/inputModality.js";
import { installPress } from "./lib/press.js";
import { installExternalLinkGuard } from "./lib/openExternal.js";
import { readCrash } from "./lib/crashLog.js";

export function bootstrap() {
  applyStoredTheme();
  installZoomShortcuts();
  installInputModality();
  installPress();
  installExternalLinkGuard();

  const root = document.getElementById("root");
  if (!root) throw new Error("Missing desktop root element");
  ReactDOM.createRoot(root).render(
    <React.StrictMode>
      <ErrorBoundary initialEntry={readCrash()}>
        <NotificationProvider>
          <App />
        </NotificationProvider>
      </ErrorBoundary>
    </React.StrictMode>,
  );
}
