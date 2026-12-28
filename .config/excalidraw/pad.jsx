import { native, failure } from "./bridge";
import React from "react";
import { createRoot } from "react-dom/client";
import { Excalidraw, serializeAsJSON } from "@excalidraw/excalidraw";
import "@excalidraw/excalidraw/index.css";

async function start() {
  const saved = await native("load");
  const initialData = saved ? JSON.parse(saved) : {};
  const dark = matchMedia("(prefers-color-scheme: dark)").matches;
  initialData.appState = { theme: dark ? "dark" : "light", ...initialData.appState };
  let timer, pending, previous = saved;
  window.flushScene = () => {
    clearTimeout(timer);
    if (!pending) return;
    const [elements, state, files] = pending;
    pending = null;
    const scene = JSON.parse(serializeAsJSON(elements, state, files, "local"));
    const { scrollX, scrollY, zoom, theme } = state;
    Object.assign(scene.appState, { scrollX, scrollY, zoom, theme });
    const data = JSON.stringify(scene);
    if (data !== previous) {
      native("save", data).then(() => { previous = data; }).catch(failure);
    }
  };
  function changed(elements, state, files) {
    if (state.isLoading) return;
    pending = [elements, state, files];
    clearTimeout(timer);
    timer = setTimeout(window.flushScene, 400);
  }
  createRoot(document.getElementById("root")).render(
    <Excalidraw initialData={initialData} onChange={changed}
      excalidrawAPI={api => { window.padAPI = api; }}
      handleKeyboardGlobally autoFocus />
  );
}
start().catch(failure);
