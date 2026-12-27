import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./lib/install"; // listen for "this site can be installed" from the very start
import { registerServiceWorker } from "./lib/push";
import "./styles.css";

registerServiceWorker(); // needed to install the app and to receive reminders

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
