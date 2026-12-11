// DineFlow core JS utilities: Theme toggle, CSRF fetch, Toasts
(function () {
  const THEME_KEY = "dineflow_theme";

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    const btn = document.getElementById("dfThemeToggle");
    if (btn) btn.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
  }

  const savedTheme = localStorage.getItem(THEME_KEY) || "light";
  applyTheme(savedTheme);

  document.addEventListener("DOMContentLoaded", () => {
    const toggle = document.getElementById("dfThemeToggle");
    if (toggle) {
      toggle.addEventListener("click", () => {
        const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
        localStorage.setItem(THEME_KEY, next);
        applyTheme(next);
      });
    }

    // Auto-dismiss flash toasts after 5 seconds
    document.querySelectorAll(".df-toast").forEach((toast) => {
      const closeBtn = toast.querySelector("[data-dismiss='toast']");
      if (closeBtn) closeBtn.addEventListener("click", () => toast.remove());
      setTimeout(() => {
        if (toast.isConnected) toast.remove();
      }, 5000);
    });
  });

  // Global helper for authenticated AJAX requests with CSRF token
  window.dfFetch = async function (url, options = {}) {
    const tokenMeta = document.querySelector('meta[name="csrf-token"]');
    const headers = Object.assign(
      { "Content-Type": "application/json" },
      options.headers || {}
    );
    if (tokenMeta && tokenMeta.content) {
      headers["X-CSRFToken"] = tokenMeta.content;
    }
    return fetch(url, Object.assign({}, options, { headers }));
  };
})();
