// Turns the coach's reply into blocks the chat can draw: headings, paragraphs, lists and tables.
// Everything stays plain text until React renders it, so a reply can never inject HTML.

const BARE_LINK = /https?:\/\/[^\s<>()|]+[^\s<>()|.,;:!?'"]/;
const TOKENS = new RegExp(
  `(\\*\\*[^*]+\\*\\*|\`[^\`]+\`|\\[[^\\]\\n]+\\]\\(https?:\\/\\/[^\\s)]+\\)|${BARE_LINK.source})`,
  "g",
);

// "**Bold**, see [View job](https://…)" becomes [{type, text, href?}]
export function parseInline(text) {
  return (text || "")
    .split(TOKENS)
    .filter(Boolean)
    .map((part) => {
      if (/^\*\*[^*]+\*\*$/.test(part)) return { type: "bold", text: part.slice(2, -2) };
      if (/^`[^`]+`$/.test(part)) return { type: "code", text: part.slice(1, -1) };
      const link = part.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
      if (link) return { type: "link", text: link[1], href: link[2] };
      if (/^https?:\/\//.test(part)) {
        return { type: "link", text: part.replace(/^https?:\/\/(www\.)?/, "").split("/")[0], href: part };
      }
      return { type: "text", text: part };
    });
}

const cells = (row) =>
  row
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((c) => c.trim());
const isRow = (line) => /^\s*\|.*\|\s*$/.test(line || "");
const isDivider = (line) => isRow(line) && /^[\s|:-]+$/.test(line) && line.includes("-");

export function parseBlocks(text) {
  const lines = (text || "").split("\n").map((l) => l.replace(/\s+$/, ""));
  const blocks = [];
  let list = null;
  const flush = () => {
    if (list) blocks.push(list);
    list = null;
  };
  // Models sometimes leave blank lines between table rows
  const nextLine = (from) => {
    let n = from;
    while (n < lines.length && !lines[n].trim()) n += 1;
    return n;
  };

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (!line.trim()) continue; // blank lines don't end a list, or its numbers would restart at 1

    const divider = nextLine(i + 1);
    if (isRow(line) && isDivider(lines[divider])) {
      flush();
      const table = { type: "table", head: cells(line), rows: [] };
      let r = nextLine(divider + 1);
      while (r < lines.length && isRow(lines[r])) {
        table.rows.push(cells(lines[r]));
        i = r;
        r = nextLine(r + 1);
      }
      if (!table.rows.length) i = divider;
      blocks.push(table);
      continue;
    }
    if (/^\s*([-*_])\1{2,}$/.test(line)) {
      flush();
      continue; // a rule between sections: the spacing already separates them
    }
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    if (heading) {
      flush();
      blocks.push({ type: "h", text: heading[1] });
      continue;
    }
    const item = line.match(/^\s*(?:[-*]|(\d+)[.)])\s+(.*)$/);
    if (item) {
      const type = item[1] ? "ol" : "ul";
      if (!list || list.type !== type) {
        flush();
        list = { type, items: [], start: item[1] ? Number(item[1]) : undefined };
      }
      list.items.push(item[2]);
      continue;
    }
    flush();
    blocks.push({ type: "p", text: line.replace(/^\s*>\s?/, "") });
  }
  flush();
  return blocks;
}
