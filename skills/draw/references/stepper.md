# Step-by-step walkthrough (a skeleton for show_widget)

**When to use it**: to explain anything that changes state. A binary search range that shrinks, two pointers, a sliding window, a stack, a DP table filling up, BFS layers, a request moving through services, a retry with backoff. The test: **does the thing have a next step?** If it does, use this. A static picture is much weaker.

## Design: write `build`, leave `render` alone

The skeleton separates two things:

- **`build(...)` returns an array of frames.** Each frame fully describes one picture: which cell has which color, where the pointers are, what the readout says. **A new topic only needs a new `build`.**
- **`render()` is dumb.** It draws the frame it is given and never needs to change.

One frame:

```
{
  tracks: [ { label: 's', cells: [ { ch: 'a', sub: '0', mark: 'lo', k: '' } ] } ],
  rows:   [ { label: 'a', on: true, pills: [ { v: '0', k: 'hot' } ] } ],
  read:   ['first line of the readout', 'second line'],
  tone:   ''
}
```

- `k` is the color: `''` neutral, `'ok'` green (settled, matched), `'hot'` amber (current focus), `'bad'` red (failed, ruled out), `'dim'` faded (already excluded)
- `mark` is the small line under a cell, for pointer names (`lo`, `hi`, `mid`)
- `tone` is the border color of the readout: `'ok'`, `'bad'` or `''`
- `rows` is an optional side panel (a hash map, buckets, an adjacency list, a DP row). Pass `[]` when there is none

## Three places to change

1. **`build()`**: your own loop, pushing one frame per step.
2. **The example buttons**: the `<button data-w>` elements in the HTML, one per input to demonstrate. Pick inputs that **cover every way out**: one success and one of each kind of failure.
3. **`EXAMPLES`**: maps each button's value to the actual input.

Leave `render()` and the event listeners alone. The controls are static HTML with listeners attached once. Rebuilding them with `innerHTML` silently drops the listeners, and the buttons stop working.

## Skeleton

Complete and ready to run, written to the rules in `widget-contract.md`. This `build()` shows **binary search**.

```html
<style>
.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.st-wrap{padding:1rem 0;font-size:14px}
.st-cell{min-width:40px;height:40px;padding:0 4px;display:flex;align-items:center;justify-content:center;border:1px solid var(--border);border-radius:var(--radius);font-family:var(--font-mono);font-size:16px;background:var(--surface-1);color:var(--text-primary)}
.st-col{display:flex;flex-direction:column;align-items:center;gap:3px}
.st-ix{font-size:11px;color:var(--text-muted);font-family:var(--font-mono);height:14px}
.st-row{display:flex;gap:6px;align-items:flex-start;flex-wrap:wrap}
.st-lab{width:104px;flex:none;color:var(--text-secondary);font-family:var(--font-mono);font-size:13px;padding-top:11px}
.st-btn{border:1px solid var(--border);background:var(--surface-1);color:var(--text-primary);border-radius:var(--radius);padding:6px 14px;font-size:13px;cursor:pointer;font-family:var(--font-mono)}
.st-btn[data-on="1"]{background:var(--bg-accent);border-color:var(--border-accent);color:var(--text-accent)}
.st-btn:disabled{opacity:.35;cursor:default}
.st-pill{border:1px solid var(--border);border-radius:var(--radius);padding:3px 9px;font-family:var(--font-mono);font-size:13px;background:var(--surface-1);color:var(--text-primary)}
.st-read{font-family:var(--font-mono);font-size:13px;line-height:1.75;border:1px solid var(--border);border-radius:var(--radius);padding:10px 12px;background:var(--surface-1);color:var(--text-primary)}
.st-sec{margin-top:16px}
</style>

<h2 class="sr-only">Step-by-step walkthrough of binary search, showing how the range shrinks</h2>

<div class="st-wrap">
  <div class="st-row" style="gap:8px">
    <div class="st-lab" style="padding-top:6px">target</div>
    <button class="st-btn" data-w="23" data-on="1">23</button>
    <button class="st-btn" data-w="2">2</button>
    <button class="st-btn" data-w="9">9</button>
  </div>

  <div id="st-tracks" class="st-sec"></div>
  <div id="st-rows" class="st-sec"></div>
  <div class="st-read st-sec" id="st-read"></div>

  <div class="st-row st-sec" style="gap:8px;align-items:center">
    <button class="st-btn" id="st-prev">Back</button>
    <button class="st-btn" id="st-next">Next</button>
    <button class="st-btn" id="st-reset">Reset</button>
    <span id="st-cnt" style="color:var(--text-muted);font-family:var(--font-mono);font-size:13px;padding-left:4px"></span>
  </div>
</div>

<script>
(function () {
  const ARR = [2, 5, 8, 12, 16, 23, 38, 56, 72, 91]
  const EXAMPLES = { 23: 23, 2: 2, 9: 9 }

  function snap(lo, hi, mid, read, tone = '') {
    const cells = ARR.map((v, i) => {
      const marks = []
      if (i === lo) marks.push('lo')
      if (i === hi) marks.push('hi')
      if (i === mid) marks.push('mid')

      let k = i < lo || i > hi ? 'dim' : ''
      if (i === mid) k = tone === 'ok' ? 'ok' : 'hot'

      return { ch: v, sub: i, mark: marks.join('/'), k }
    })

    return { tracks: [{ label: 'arr', cells }], rows: [], read, tone }
  }

  function build(target) {
    const out = []
    let lo = 0
    let hi = ARR.length - 1
    out.push(snap(lo, hi, -1, [`lo = ${lo}, hi = ${hi}`, 'Closed range [lo, hi]: both ends can still be the answer']))

    while (lo <= hi) {
      const mid = (lo + hi) >> 1
      out.push(snap(lo, hi, mid, [`lo = ${lo}, hi = ${hi}, mid = ${mid}`, `arr[${mid}] = ${ARR[mid]}  vs  target = ${target}`]))

      if (ARR[mid] === target) {
        out.push(snap(mid, mid, mid, ['Found', `arr[${mid}] = ${target}  ->  return ${mid}`], 'ok'))

        return out
      }

      if (ARR[mid] < target) {
        lo = mid + 1
        out.push(snap(lo, hi, -1, ['arr[mid] < target', `The left half is out: lo = mid + 1 = ${lo}`]))
      } else {
        hi = mid - 1
        out.push(snap(lo, hi, -1, ['arr[mid] > target', `The right half is out: hi = mid - 1 = ${hi}`]))
      }
    }

    out.push(snap(lo, hi, -1, ['lo > hi: the range is empty', 'Not found  ->  return -1'], 'bad'))

    return out
  }

  const TONES = { ok: 'success', hot: 'warning', bad: 'danger' }
  const el = id => document.getElementById(id)
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
  const paint = k => TONES[k]
    ? `background:var(--bg-${TONES[k]});border-color:var(--border-${TONES[k]});color:var(--text-${TONES[k]})`
    : ''

  const cell = c => `<div class="st-col"${c.k === 'dim' ? ' style="opacity:.3"' : ''}><div class="st-cell" style="${paint(c.k)}">${esc(c.ch)}</div><div class="st-ix">${esc(c.sub)}</div><div class="st-ix" style="color:var(--text-accent)">${esc(c.mark || '')}</div></div>`
  const track = t => `<div class="st-row" style="margin-bottom:10px"><div class="st-lab">${esc(t.label)}</div><div class="st-row">${t.cells.map(cell).join('')}</div></div>`
  const pill = p => `<span class="st-pill" style="${paint(p.k)}">${esc(p.v)}</span>`
  const row = r => `<div class="st-row" style="gap:6px;align-items:center;margin-bottom:6px${r.on ? '' : ';opacity:.4'}"><div class="st-cell" style="min-width:26px;height:24px;font-size:13px;${r.on ? paint('hot') : ''}">${esc(r.label)}</div>${r.pills.map(pill).join('')}</div>`

  const picks = document.querySelectorAll('[data-w]')
  let frames = build(EXAMPLES[picks[0].dataset.w])
  let at = 0

  function render() {
    const f = frames[at]
    el('st-tracks').innerHTML = f.tracks.map(track).join('')
    el('st-rows').innerHTML = f.rows.map(row).join('')
    el('st-read').innerHTML = f.read.map(esc).join('<br>')
    el('st-read').style.borderColor = TONES[f.tone] ? `var(--border-${TONES[f.tone]})` : 'var(--border)'
    el('st-cnt').textContent = `${at + 1} / ${frames.length}`
    el('st-prev').disabled = at === 0
    el('st-next').disabled = at === frames.length - 1
  }

  function go(to) {
    at = Math.min(Math.max(to, 0), frames.length - 1)
    render()
  }

  picks.forEach(b => b.addEventListener('click', () => {
    picks.forEach(x => x.setAttribute('data-on', x === b ? '1' : '0'))
    frames = build(EXAMPLES[b.dataset.w])
    go(0)
  }))
  el('st-prev').addEventListener('click', () => go(at - 1))
  el('st-next').addEventListener('click', () => go(at + 1))
  el('st-reset').addEventListener('click', () => go(0))
  render()
})()
</script>
```

## Avoid

- **Explanations inside the widget.** It holds the visual and the readouts. Paragraphs go in the normal reply.
- **Animation for its own sake.** Step buttons beat autoplay, because the user wants to stop at a step and think.
- **Too many examples.** Three or four buttons, each covering a different way out.
- **Large data.** It has to fit in one glance: 10 elements for binary search, not 100.
