/**
 * W15.03: saves of one form go out one after another. While a save is on its way, further changes wait
 * and only the newest of them follows; it carries the revision the server answered, so two quick
 * changes never race and an answer that arrives late can never overwrite a newer one.
 */

export type SaveCallbacks<R> = {
  /** The server stored it. `settled` is true when nothing else waits, the form may take the answer */
  saved: (result: R, settled: boolean) => void
  /** Not stored. Waiting changes are dropped too: they were built on top of the failed one */
  failed: (error: unknown) => void
}

export class SaveQueue<T, R extends { revision: number }> {
  private running = false
  private waiting: T | null = null
  revision: number
  private readonly send: (value: T, revision: number) => Promise<R>
  private readonly on: SaveCallbacks<R>

  // No parameter properties: the tests run this file with Node's type stripping
  constructor(revision: number, send: (value: T, revision: number) => Promise<R>, on: SaveCallbacks<R>) {
    this.revision = revision
    this.send = send
    this.on = on
  }

  get busy() {
    return this.running
  }

  submit(value: T) {
    if (this.running) this.waiting = value
    else void this.run(value)
  }

  private async run(value: T) {
    this.running = true
    try {
      const result = await this.send(value, this.revision)
      this.revision = result.revision
      const next = this.waiting
      this.waiting = null
      this.on.saved(result, next === null)
      if (next !== null) return void this.run(next)
    } catch (error) {
      this.waiting = null
      this.running = false
      this.on.failed(error)
      return
    }
    this.running = false
  }
}
