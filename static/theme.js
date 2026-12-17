// Dark mode: applies the saved theme, and lets Settings change it.
// Loaded in <head>, before the page is drawn, so a dark page never flashes white.
const Theme = {
  KEY: "theme",

  get() {
    return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
  },

  // Shows a theme without saving it, then tells the page (the chart needs to redraw).
  apply(name) {
    document.documentElement.dataset.theme = name === "dark" ? "dark" : "light";
    document.dispatchEvent(new Event("themechange"));
  },

  set(name) {
    this.apply(name);
    try { localStorage.setItem(this.KEY, this.get()); } catch { /* storage blocked: lasts until reload */ }
  },

  saved() {
    try { return localStorage.getItem(this.KEY); } catch { return null; }
  }
};

Theme.apply(Theme.saved());

// Another tab changed the theme, so match it.
window.addEventListener("storage", (e) => {
  if (e.key === Theme.KEY) Theme.apply(e.newValue);
});
