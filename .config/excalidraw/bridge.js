window.EXCALIDRAW_ASSET_PATH = "sketchpad://local/";
export const native = (action, value = "") =>
  window.webkit.messageHandlers.pad.postMessage({ action, value });
export function failure(error) {
  document.getElementById("error").textContent = String(error);
  native("error", String(error));
}
window.addEventListener("error", e => failure(e.message));

// Excalidraw detects clipboard capabilities at import time. WebKit doesn't
// expose its secure-context clipboard API to app-specific URL schemes.
if (!window.ClipboardItem) {
  window.ClipboardItem = class {
    constructor(items) { this.items = items; }
    getType(type) { return this.items[type]; }
  };
}
Object.defineProperty(navigator, "clipboard", { value: {
  async write(items) {
    const png = await items[0].getType("image/png");
    const data = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reject;
      reader.readAsDataURL(png);
    });
    await native("png", data.split(",")[1]);
  },
  writeText: text => native("text", text),
}});
