let started = false;

// Keep third-party requests out of the loading animation and preview builds.
export function initAdsense() {
  const config = document.querySelector('meta[name="uchiwa-adsense"]');
  if (started || !config?.content || window.location.hostname !== "www.uchiwa-design.net") return;
  started = true;

  const slots = [...document.querySelectorAll("ins.adsbygoogle[data-ad-slot]")];
  const script = document.createElement("script");
  script.async = true;
  script.crossOrigin = "anonymous";
  script.src = config.content;

  script.addEventListener("load", () => {
    let next = 0;
    let observer;

    function initializeSlots() {
      observer?.disconnect();
      // AdSense consumes uninitialized manual slots in document order.
      while (next < slots.length) {
        const slot = slots[next];
        if (slot.hasAttribute("data-adsbygoogle-status")) {
          next++;
          continue;
        }
        if (slot.getBoundingClientRect().width <= 0) {
          if (typeof ResizeObserver !== "undefined") {
            observer ??= new ResizeObserver(initializeSlots);
            observer.observe(slot);
          }
          return;
        }
        try {
          (window.adsbygoogle = window.adsbygoogle || []).push({});
          next++;
        } catch (error) {
          console.warn("AdSense initialization failed", error);
          return;
        }
      }
    }

    initializeSlots();
  }, { once: true });

  // A blocked or failed ad script must not affect the rest of the website.
  script.addEventListener("error", () => {}, { once: true });
  document.head.append(script);
}
