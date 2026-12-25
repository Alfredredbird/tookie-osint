"use strict";

// Reads and shows the data harvested from a profile (-H).
window.TookieData = (() => {
  // Accepts the object from JSON, or the "name: value; name: value" CSV cell.
  function read(data) {
    if (typeof data === "string") {
      return Object.fromEntries(data.split(/; (?=\w+: )/).map(splitField).filter(Boolean));
    }
    return Object.fromEntries(Object.entries(data || {}).filter(([, value]) => value));
  }

  function splitField(line) {
    const match = line.trim().match(/^(\w+): (.+)$/);
    return match ? [match[1], match[2]] : null;
  }

  function list(fields) {
    const element = document.createElement("dl");
    element.className = "site-data";
    for (const [name, value] of Object.entries(fields)) {
      const term = document.createElement("dt");
      const detail = document.createElement("dd");
      term.textContent = name.replaceAll("_", " ");
      detail.textContent = value;
      element.append(term, detail);
    }
    return element;
  }

  return { read, splitField, list };
})();
