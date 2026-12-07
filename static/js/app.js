/* Global UI utilities: Light/Dark Theme toggle & CSRF helper */
(function () {
  const html = document.documentElement;
  const saved = localStorage.getItem("advitt_theme") || "light";
  html.setAttribute("data-bs-theme", saved);

  document.addEventListener("DOMContentLoaded", function () {
    const btn = document.getElementById("themeToggleBtn");
    if (!btn) return;
    const syncIcon = () => {
      const dark = html.getAttribute("data-bs-theme") === "dark";
      btn.innerHTML = dark
        ? '<i class="bi bi-sun-fill"></i><span class="d-lg-none ms-1">Light</span>'
        : '<i class="bi bi-moon-stars-fill"></i><span class="d-lg-none ms-1">Dark</span>';
    };
    syncIcon();
    btn.addEventListener("click", function () {
      const next = html.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
      html.setAttribute("data-bs-theme", next);
      localStorage.setItem("advitt_theme", next);
      syncIcon();
    });
  });

  window.getCsrfToken = function () {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  };
})();
