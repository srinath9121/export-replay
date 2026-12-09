(() => {
  if (location.origin !== "https://export-replay.vercel.app") return;

  window.va = window.va || function () {
    (window.vaq = window.vaq || []).push(arguments);
  };
  window.va("beforeSend", (event) => {
    if (event.type !== "pageview") return null;
    const url = new URL(event.url, location.origin);
    return { ...event, url: url.origin + url.pathname };
  });

  const script = document.createElement("script");
  script.src = "/_vercel/insights/script.js";
  document.head.append(script);
})();
