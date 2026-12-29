/* Collects the microphone's samples and hands them over as 16 bit numbers, a tenth of a second at a time. */
registerProcessor("recorder", class extends AudioWorkletProcessor {
  piece = new Int16Array(1600);
  filled = 0;

  process([[samples]]) {
    for (const sample of samples ?? []) {
      this.piece[this.filled++] = Math.max(-1, Math.min(1, sample)) * 32767;
      if (this.filled === this.piece.length) {
        this.port.postMessage(this.piece.buffer.slice(0));
        this.filled = 0;
      }
    }
    return true;
  }
});
