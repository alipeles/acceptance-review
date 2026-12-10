// Keeping a screen current while a run is still going (#463).
//
// The screen reads its route again every POLL_MS and redraws, until what it
// drew says nothing is going any more; that last draw is the run's final
// state, shown without a reload. Each read is one ordinary GET: no connection
// is held open, and the run never waits on the viewer. Leaving the screen
// stops the loop. No DOM here, so tests can drive it with fakes.

export const POLL_MS = 2000;

export function sleep(ms = POLL_MS) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// first:   what the screen drew from its first read.
// read():  reads the route again (a promise).
// draw(v): redraws from a fresh read and returns what it drew.
// watched(drawn): true while the screen should keep reading.
// still(): false once the reader has moved to another screen.
// wait():  the pause between reads.
//
// Resolves 'ended' after drawing a state that is no longer watched, or 'left'
// when the reader moved away first.
export async function keepCurrent({ first, read, draw, watched, still, wait = () => sleep() }) {
  let drawn = first;
  while (watched(drawn)) {
    await wait();
    if (!still()) return 'left';
    let value;
    try {
      value = await read();
    } catch {
      // A read that fails (the server restarting, say) is tried again.
      continue;
    }
    if (!still()) return 'left';
    drawn = draw(value);
  }
  return 'ended';
}
