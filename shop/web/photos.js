// A list of photos to put in order: drag one onto another, or use its
// buttons. The first is the main photo.

import { el } from "/static/shop.js";

// list is an <ol>. get and set read and replace the photos array; src
// gives a photo's image URL. With onRemove, each has a Remove button too.
// onChange is called after each change the user makes.
export function photoList(list, { get, set, src, onRemove, onChange = () => {} }) {
  let dragged = null;

  function move(from, to) {
    const photos = [...get()];
    const [photo] = photos.splice(from, 1);
    photos.splice(to, 0, photo);
    set(photos);
    draw();
    onChange();
    list.children[to]?.querySelector("img")?.focus();
  }

  function draw() {
    const photos = get();
    list.replaceChildren(...photos.map((photo, i) => {
      const li = el("li", { draggable: true },
        el("img", { src: src(photo), alt: `Photo ${i + 1}`, tabIndex: 0 }),
        i === 0 ? el("span", { className: "badge" }, "Main") : null,
        // The same row of icons on every photo, and Make main below it.
        el("div", { className: "photo-actions" },
           el("button", { type: "button", className: "icon", "aria-label": `Move photo ${i + 1} earlier`,
                          disabled: i === 0, onclick: () => move(i, i - 1) }, "←"),
           el("button", { type: "button", className: "icon", "aria-label": `Move photo ${i + 1} later`,
                          disabled: i === photos.length - 1, onclick: () => move(i, i + 1) }, "→"),
           onRemove ? el("button", { type: "button", className: "icon", "aria-label": `Remove photo ${i + 1}`,
                                     onclick: () => {
                                       onRemove(photo);
                                       set(get().filter((p) => p !== photo));
                                       draw();
                                       onChange();
                                     } }, "✕") : null),
        i > 0 ? el("button", { type: "button", className: "secondary small make-main",
                               onclick: () => move(i, 0) }, "Make main") : null);
      li.addEventListener("dragstart", (event) => {
        dragged = i;
        event.dataTransfer.effectAllowed = "move";
        // Firefox starts a drag only with some data set.
        event.dataTransfer.setData("text/plain", String(i));
      });
      li.addEventListener("dragover", (event) => {
        if (dragged === null) return;
        event.preventDefault();
        li.classList.add("over");
      });
      li.addEventListener("dragleave", () => li.classList.remove("over"));
      li.addEventListener("drop", (event) => {
        if (dragged === null) return;
        event.preventDefault();
        event.stopPropagation();
        const from = dragged;
        dragged = null;
        if (from !== i) move(from, i);
        else draw();
      });
      li.addEventListener("dragend", () => {
        dragged = null;
        draw();
      });
      return li;
    }));
  }

  draw();
  return { draw };
}
